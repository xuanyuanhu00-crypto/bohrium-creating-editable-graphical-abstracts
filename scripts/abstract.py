#!/usr/bin/env python3
"""Compose a layered graphical abstract and a source-to-visual evidence map."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET


SVG = '{http://www.w3.org/2000/svg}'
INK = '{http://www.inkscape.org/namespaces/inkscape}'
ET.register_namespace('', SVG[1:-1])
ET.register_namespace('inkscape', INK[1:-1])
ET.register_namespace('xlink', 'http://www.w3.org/1999/xlink')
ROLES = {'question': 'Research question', 'method': 'Method', 'result': 'Core result', 'conclusion': 'Conclusion'}
INK_COLOR, TEXT_COLOR, ACCENT = '#19303D', '#3A5260', '#1B7273'


def add(parent, tag, value=None, **attrs):
    node = ET.SubElement(parent, SVG + tag, {k.replace('_', '-'): str(v) for k, v in attrs.items()})
    node.text = value
    return node


def line_text(parent, value, x, y, size, **attrs):
    return add(parent, 'text', value, x=x, y=y, font_size=size, **attrs)


def width_of(text, size):
    def em(c):
        if unicodedata.combining(c):
            return 0
        if unicodedata.east_asian_width(c) in 'WF' or c in 'MW@%':
            return 1
        return 0.36 if c in 'ilI.,:;!| ' else 0.73 if c.isupper() else 0.61

    return sum(map(em, text)) * size


def wrap(text, limit, size):
    lines = []
    for paragraph in text.split('\n'):
        current = ''
        words = re.findall(r'[\u2E80-\u9FFF\uAC00-\uD7A3\uFF00-\uFFEF]|[^\s\u2E80-\u9FFF\uAC00-\uD7A3\uFF00-\uFFEF]+|\s+', paragraph)
        for part in words:
            candidate = (current + part).lstrip()
            if current.strip() and width_of(candidate.rstrip(), size) > limit:
                lines.append(current.rstrip())
                candidate = part.lstrip()
            if width_of(candidate.rstrip(), size) > limit:
                raise ValueError(f'text token {candidate[:45]!r} exceeds the available width')
            current = candidate
        lines.append(current.rstrip())
    return lines


def text_box(group, text, x, y, width, size, *, fill=TEXT_COLOR, bold=False):
    spacing = size * 1.25
    lines = wrap(text, width, size)
    value = line_text(group, None, x, y + size * 0.85, size, fill=fill, font_weight='bold' if bold else 'normal')
    for index, line in enumerate(lines):
        add(value, 'tspan', line, x=x, y=y + size * 0.85 + spacing * index)
    return spacing * len(lines)


def finite(number, context, positive=False):
    try:
        result = float(number)
    except (TypeError, ValueError):
        raise ValueError(f'{context}: expected a number') from None
    if not math.isfinite(result) or (positive and result <= 0):
        raise ValueError(f'{context}: expected a finite{" positive" if positive else ""} number')
    return result


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(data)
    return digest.hexdigest()


class Page:
    def __init__(self, spec, directory):
        self.directory = directory
        self.ids = set()
        self.objects = {}
        self.evidence = spec['evidence']
        self.warnings = []
        for key, source in self.evidence.items():
            if not all(isinstance(source.get(field), str) and source[field].strip()
                       for field in ('source', 'locator', 'statement')):
                raise ValueError(f'evidence {key!r} needs a source, locator and statement')
            path = directory / source['source']
            if path.is_file():
                fingerprint = sha(path)
                if 'sha256' in source and source['sha256'] != fingerprint:
                    raise ValueError(f'evidence {key!r} checksum did not match the file')
                source['sha256'] = fingerprint
            else:
                self.warnings.append(f'evidence {key!r} source was not available at the indicated path')

    def group(self, parent, spec, kind):
        name = spec['id']
        if not re.fullmatch(r'[A-Za-z_][\w.-]*', name) or name in self.ids or name.startswith('figure-'):
            raise ValueError(f'invalid, reserved or duplicate object ID {name!r}')
        refs = spec['evidence']
        if not isinstance(refs, list) or not refs or any(ref not in self.evidence for ref in refs):
            raise ValueError(f'{name}: give a nonempty list of known evidence IDs')
        self.ids.add(name)
        self.objects[name] = {'kind': kind, 'evidence': refs}
        return add(parent, 'g', id=name, data_evidence=' '.join(refs))

    def sequence(self, group, spec, x, y, width):
        steps = spec['steps']
        if not steps:
            raise ValueError(f'{spec["id"]}: provide at least one step')
        gap = 27
        cell = (width - gap * (len(steps) - 1)) / len(steps)
        if cell < 58:
            raise ValueError(f'{spec["id"]}: sequence too wide for the available panel')
        size, padding = 18, 9
        box_height = 22 + max(len(wrap(step['label'], cell - padding * 2, size)) for step in steps) * size * 1.25
        for index, step in enumerate(steps):
            start = x + index * (cell + gap)
            if index:
                mid = y + box_height / 2
                add(group, 'path', d=f'M{start - gap + 5:g} {mid:g} H{start - 6:g}', stroke=ACCENT,
                    stroke_width=2, fill='none', marker_end='url(#figure-arrow)')
            tile = self.group(group, step, 'method_step')
            add(tile, 'rect', x=start, y=y, width=cell, height=box_height, rx=6, fill='#EAF3F1', stroke='#C6D9D5')
            text_box(tile, step['label'], start + padding, y + 10, cell - padding * 2, size, fill=INK_COLOR)
        self.objects[spec['id']]['ordered_steps'] = [step['id'] for step in steps]
        return box_height

    def bars(self, group, spec, x, y, width):
        source = (self.directory / spec['source']).resolve()
        if source.suffix.lower() not in ('.csv', '.tsv'):
            raise ValueError(f'{spec["id"]}: provide a source CSV or TSV')
        key_field, value_field = spec['key_column'], spec['value_column']
        unit = spec['unit']
        if not isinstance(unit, str) or not unit.strip():
            raise ValueError(f'{spec["id"]}: give a unit or identify the values as dimensionless')
        unit_field = spec.get('unit_column')
        fields = {key_field, value_field} | ({unit_field} if unit_field else set())
        selected = {}
        header_line = spec.get('header_row', 1)
        if not isinstance(header_line, int) or header_line < 1:
            raise ValueError('header_row must be a positive physical row number')
        with source.open(encoding='utf-8-sig', newline='') as stream:
            for _ in range(header_line - 1):
                next(stream, None)
            reader = csv.reader(stream, delimiter='\t' if source.suffix.lower() == '.tsv' else ',', strict=True)
            names = next(reader, [])
            if not fields <= set(names) or len(names) != len(set(names)):
                raise ValueError(f'{spec["id"]}: missing or duplicated source field names')
            row_number = header_line + reader.line_num
            for values in reader:
                row = dict(zip(names, values))
                label = row.get(key_field, '').strip()
                if label:
                    if label in selected:
                        raise ValueError(f'{spec["id"]}: duplicated measurement key {label!r}')
                    selected[label] = (row_number, row)
                row_number = header_line + reader.line_num
        parsed = []
        keys = set()
        for item in spec['rows']:
            key = str(item['key']).strip()
            if key not in selected or key in keys:
                raise ValueError(f'{spec["id"]}: missing or repeated selected measurement key {key!r}')
            keys.add(key)
            number, row = selected[key]
            if unit_field and (row.get(unit_field) or '').strip() != unit:
                raise ValueError(f'{spec["id"]}: units on source row {number} do not match {unit!r}')
            value = finite(row[value_field], f'{spec["id"]}, row {number}')
            rendered = format(value, spec['value_format']) if 'value_format' in spec else row[value_field].strip()
            parsed.append((key, item, number, value, rendered))
        if not parsed:
            raise ValueError(f'{spec["id"]}: select at least one measurement')
        values = [item[3] for item in parsed]
        low, high = min(0, *values), max(0, *values)
        scale_range = high - low if high != low else 1
        label_width = max(width_of(item[1]['label'], 17) for item in parsed) + 16
        value_width = max(width_of(item[4], 17) for item in parsed) + 12
        bar_width = width - label_width - value_width
        if bar_width < 42:
            raise ValueError(f'{spec["id"]}: value or group labels leave too little space for the encoding')
        x0 = x + label_width + bar_width * (-low) / scale_range
        sha256 = sha(source)
        step = 34
        line_text(group, unit, x + width, y + 13, 16, fill=TEXT_COLOR, text_anchor='end')
        top = y + 25
        add(group, 'line', x1=x0, x2=x0, y1=top-3, y2=top + step * len(parsed) - 7, stroke='#A8BAC0', stroke_width=1)
        for index, (key, item, number, value, notation) in enumerate(parsed):
            name = item.get('id') or spec['id'] + '-value-' + hashlib.sha256(key.encode()).hexdigest()[:16]
            item = {**item, 'id': name}
            part = self.group(group, item, 'source_value')
            cy = top + step * index + 8
            length = bar_width * abs(value) / scale_range
            line_text(part, item['label'], x, cy + 5, 17, fill=INK_COLOR)
            add(part, 'rect', x=x0 if value >= 0 else x0 - length, y=cy - 8,
                width=length, height=16, fill=ACCENT if value >= 0 else '#985136')
            line_text(part, notation, x + width, cy + 5, 17, fill=INK_COLOR, text_anchor='end')
            self.objects[name].update(source_row=number, source_key=key, value_field=value_field, unit=unit,
                                      value=value, displayed_value=notation, length=length)
        self.objects[spec['id']].update(source=str(source), sha256=sha256, key_field=key_field, unit_field=unit_field,
                                        unit=unit, baseline=0, scale='linear', value_domain=[low, high])
        return 25 + step * len(parsed)

    def embedded_svg(self, group, spec, x, y, width):
        source = (self.directory / spec['source']).resolve()
        content = ET.parse(source).getroot()
        if content.tag != SVG + 'svg' or not content.get('viewBox'):
            raise ValueError(f'{spec["id"]}: inline asset must be an SVG with a viewBox')
        _, _, view_width, view_height = [finite(v, 'viewBox') for v in re.split(r'[\s,]+', content.get('viewBox').strip())]
        if view_width <= 0 or view_height <= 0:
            raise ValueError(f'{spec["id"]}: SVG viewBox must be positive')
        height = finite(spec.get('height', width * view_height / view_width), 'inline SVG height', positive=True)
        prefix = 'figure-inline-' + spec['id'] + '--'
        ids = [node.get('id') for node in content.iter() if node.get('id')]
        if len(set(ids)) != len(ids):
            raise ValueError(f'{spec["id"]}: imported SVG contains duplicate IDs')
        renamed = {key: prefix + key for key in ids}
        if set(renamed.values()) & self.ids:
            raise ValueError(f'{spec["id"]}: imported SVG ID collision')
        for node in content.iter():
            local = node.tag.split('}')[-1].lower()
            if local.startswith('animate') or local in ('script', 'foreignobject', 'style', 'a', 'set', 'image', 'discard', 'mpath'):
                raise ValueError(f'{spec["id"]}: inline SVG contains unsupported active, style or raster content')
            for key, value in list(node.attrib.items()):
                attr = key.split('}')[-1].lower()
                if attr.startswith('on'):
                    raise ValueError(f'{spec["id"]}: inline SVG contains an event handler')
                if attr == 'id':
                    node.set(key, renamed[value])
                if attr == 'href':
                    if not value.startswith('#') or value[1:] not in renamed:
                        raise ValueError(f'{spec["id"]}: inline SVG reference must target a local ID')
                    node.set(key, '#' + renamed[value[1:]])
                if re.search(r'url\s*\(', value, re.I):
                    def replace(match):
                        dest = match[1].strip(' \t\'"')
                        if not dest.startswith('#') or dest[1:] not in renamed:
                            raise ValueError(f'{spec["id"]}: inline SVG URL must target a local ID')
                        return f'url(#{renamed[dest[1:]]})'

                    node.set(key, re.sub(r'url\s*\(([^)]+)\)', replace, value, flags=re.I))
        self.ids.update(renamed.values())
        content.attrib.update(x=str(x), y=str(y), width=str(width), height=str(height), preserveAspectRatio='xMidYMid meet')
        group.append(content)
        self.objects[spec['id']].update(source=str(source), sha256=sha(source), inline_ids=renamed)
        return height

    def block(self, parent, spec, x, y, width):
        mode = spec['kind']
        group = self.group(parent, spec, mode)
        if mode == 'text':
            self.objects[spec['id']]['text'] = spec['text']
            return text_box(group, spec['text'], x, y, width, finite(spec.get('size', 22), 'body size', positive=True))
        if mode == 'sequence':
            return self.sequence(group, spec, x, y, width)
        if mode == 'bars':
            return self.bars(group, spec, x, y, width)
        if mode == 'svg':
            return self.embedded_svg(group, spec, x, y, width)
        raise ValueError(f'unsupported abstract block kind {mode!r}')


def compose(spec, directory):
    page = Page(spec, directory)
    sections = spec['sections']
    roles = [row['role'] for row in sections]
    if not sections or roles != [role for role in ROLES if role in roles]:
        raise ValueError('provide one or more distinct sections in question, method, result, conclusion order')
    gaps = spec.get('missing_roles', {})
    if set(gaps) != set(ROLES) - set(roles) or any(not isinstance(reason, str) or not reason.strip() for reason in gaps.values()):
        raise ValueError('identify the reason for each missing role in missing_roles')
    columns = spec.get('columns', min(2, len(sections)))
    if type(columns) is not int or not 1 <= columns <= len(sections):
        raise ValueError('columns must fit the number of sections')
    width, height = [finite(spec.get(key, default), key, positive=True) for key, default in [('width', 1120), ('height', 660)]]
    width_mm = finite(spec.get('width_mm', 185), 'width_mm', positive=True)
    svg = ET.Element(SVG + 'svg', {'viewBox': f'0 0 {width:g} {height:g}', 'width': f'{width_mm:g}mm',
                                   'height': f'{width_mm * height / width:.8g}mm',
                                   'font-family': spec.get('font', 'DejaVu Sans, sans-serif')})
    add(svg, 'title', spec['title'])
    definitions = add(svg, 'defs')
    arrow = add(definitions, 'marker', id='figure-arrow', markerWidth=8, markerHeight=8, refX=7, refY=4,
                orient='auto', viewBox='0 0 8 8', markerUnits='userSpaceOnUse')
    add(arrow, 'path', d='M0 0 L8 4 L0 8 Z', fill=ACCENT)
    background = add(svg, 'g', id='figure-header')
    background.attrib.update({INK + 'groupmode': 'layer', INK + 'label': 'Canvas and heading'})
    add(background, 'rect', x=0, y=0, width=width, height=height, fill='#F4F5F2')
    margin, gap, inset = 32, 18, 22
    y = margin + text_box(background, spec['title'], margin, margin, width - 2 * margin, 37, fill=INK_COLOR, bold=True)
    if spec.get('subtitle'):
        y += text_box(background, spec['subtitle'], margin, y + 1, width - 2 * margin, 19) + 2
    top = y + 17
    rows = math.ceil(len(sections) / columns)
    panel_w = (width - 2 * margin - (columns - 1) * gap) / columns
    panel_h = (height - top - margin - (rows - 1) * gap) / rows
    if panel_w < 160 or panel_h < 95:
        raise ValueError('canvas does not leave enough space for the requested section layout')
    for index, spec_panel in enumerate(sections):
        x = margin + index % columns * (panel_w + gap)
        y = top + index // columns * (panel_h + gap)
        panel = page.group(svg, spec_panel, spec_panel['role'])
        panel.attrib.update({INK + 'groupmode': 'layer', INK + 'label': f'{ROLES[spec_panel["role"]]} · {spec_panel["title"]}'})
        add(panel, 'rect', x=x, y=y, width=panel_w, height=panel_h, rx=9, fill='#FFFFFF', stroke='#D8E1DC')
        w = panel_w - 2 * inset
        role = ROLES[spec_panel['role']]
        line_text(panel, role, x + inset, y + 26, 16, fill=ACCENT, font_weight='bold')
        current = y + 34 + text_box(panel, spec_panel['title'], x + inset, y + 34, w, 24, fill=INK_COLOR, bold=True) + 10
        page.objects[spec_panel['id']].update(role=spec_panel['role'], title=spec_panel['title'])
        if not spec_panel['blocks']:
            raise ValueError(f'{spec_panel["id"]}: provide at least one content block')
        for block in spec_panel['blocks']:
            current += page.block(panel, block, x + inset, current, w) + 12
        if current - 12 > y + panel_h - inset:
            raise ValueError(f'{spec_panel["id"]}: content exceeds its panel; shorten labels or expand the canvas')
    return svg, {'version': '1.0.0', 'reading_order': [panel['id'] for panel in sections], 'missing_roles': gaps,
                 'evidence': page.evidence, 'objects': page.objects, 'warnings': page.warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec', type=Path)
    parser.add_argument('--svg', type=Path, required=True)
    parser.add_argument('--audit', type=Path, required=True)
    args = parser.parse_args()
    try:
        spec = json.loads(args.spec.read_text(encoding='utf-8-sig'))
        if len({args.spec.resolve(), args.svg.resolve(), args.audit.resolve()}) != 3:
            raise ValueError('spec, SVG and audit destinations must be different')
        graph, audit = compose(spec, args.spec.resolve().parent)
        args.svg.parent.mkdir(parents=True, exist_ok=True)
        args.audit.parent.mkdir(parents=True, exist_ok=True)
        ET.indent(graph, space='  ')
        ET.ElementTree(graph).write(args.svg, encoding='utf-8', xml_declaration=True)
        args.audit.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'svg': str(args.svg), 'warnings': audit['warnings']}, ensure_ascii=True))
    except (OSError, KeyError, TypeError, ValueError, ET.ParseError, csv.Error) as error:
        parser.exit(2, f'abstract: {error}\n')


if __name__ == '__main__':
    main()
