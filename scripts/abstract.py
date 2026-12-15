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


class LayoutError(ValueError):
    """An intact scientific block cannot fit its allotted space."""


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
                raise LayoutError(f'text token {candidate[:45]!r} exceeds the available width')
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

    def measurement_rows(self, spec, extra_fields=()):
        source = (self.directory / spec['source']).resolve()
        if source.suffix.lower() not in ('.csv', '.tsv'):
            raise ValueError(f'{spec["id"]}: provide a source CSV or TSV')
        key_field, value_field = spec['key_column'], spec['value_column']
        unit = spec['unit']
        if not isinstance(unit, str) or not unit.strip():
            raise ValueError(f'{spec["id"]}: give a unit or identify the values as dimensionless')
        unit_field = spec.get('unit_column')
        fields = {key_field, value_field, *extra_fields} | ({unit_field} if unit_field else set())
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
        missing = spec.get('missing_values', [])
        if not isinstance(missing, list) or any(not isinstance(v, str) for v in missing):
            raise ValueError('missing_values must list source tokens')
        missing = {v.strip() for v in missing}
        for token in missing:
            try:
                number = float(token)
            except ValueError:
                continue
            if math.isfinite(number):
                raise ValueError('a measured number cannot be a missing token')
        for item in spec['rows']:
            key = str(item['key']).strip()
            if key not in selected or key in keys:
                raise ValueError(f'{spec["id"]}: missing or repeated selected measurement key {key!r}')
            keys.add(key)
            number, row = selected[key]
            if value_field in row and row[value_field].strip() in missing:
                if unit_field and (row.get(unit_field) or '').strip() not in ('', unit):
                    raise ValueError(f'{spec["id"]}: units on unmeasured source row {number} conflict')
                if extra_fields:
                    raise ValueError('intervals need a measured estimate. Report a missing estimate separately')
                parsed.append((key, item, number, None, spec.get('missing_label', 'NA'), row))
                if not isinstance(parsed[-1][4], str) or not parsed[-1][4].strip():
                    raise ValueError('provide a visible missing_label')
                self.warnings.append(f'{spec["id"]}: missing observation on source row {number}, no bar drawn')
                continue
            if unit_field and (row.get(unit_field) or '').strip() != unit:
                raise ValueError(f'{spec["id"]}: units on source row {number} do not match {unit!r}')
            value = finite(row[value_field], f'{spec["id"]}, row {number}')
            rendered = format(value, spec['value_format']) if 'value_format' in spec else row[value_field].strip()
            parsed.append((key, item, number, value, rendered, row))
        if not parsed:
            raise ValueError(f'{spec["id"]}: select at least one measurement')
        return source, parsed

    def bars(self, group, spec, x, y, width, *, text_pt=None):
        source, parsed = self.measurement_rows(spec)
        unit = spec['unit']
        key_field, value_field = spec['key_column'], spec['value_column']
        unit_field = spec.get('unit_column')
        values = [item[3] for item in parsed if item[3] is not None]
        if not values:
            raise ValueError('no measured observations for the bar scale')
        low, high = min(0, *values), max(0, *values)
        scale_range = high - low if high != low else 1
        if text_pt is None:
            label_size, unit_size, label_gap, value_gap = 17, 16, 16, 12
            step, top_gap, radius, descent, min_bar_width = 34, 25, 8, 5, 42
            display_values = [item[4] for item in parsed]
        else:
            label_size = text_pt
            label_gap, value_gap = text_pt, text_pt
            step, top_gap, radius, descent = text_pt * 1.30, text_pt * 0.31, text_pt * 0.36, text_pt * 0.33
            min_bar_width = text_pt * 5
            display_values = [f'{item[4]} {unit}' if item[3] is not None else item[4] for item in parsed]
        label_width = max(width_of(item[1]['label'], label_size) for item in parsed) + label_gap
        value_width = max(width_of(label, label_size) for label in display_values) + value_gap
        bar_width = width - label_width - value_width
        if bar_width < min_bar_width:
            raise LayoutError(f'{spec["id"]}: value, unit or group labels leave too little space for the encoding')
        x0 = x + label_width + bar_width * (-low) / scale_range
        sha256 = sha(source)
        top = y + top_gap
        if text_pt is None:
            unit_y, axis_start, axis_end, axis_stroke = y + 13, top - 3, top + step * len(parsed) - 7, 1
            line_text(group, unit, x + width, unit_y, unit_size, fill=TEXT_COLOR, text_anchor='end')
        else:
            axis_start, axis_end, axis_stroke = top - radius, top + step * (len(parsed) - 1) + radius * 2, 0.55
        add(group, 'line', x1=x0, x2=x0, y1=axis_start, y2=axis_end, stroke='#A8BAC0', stroke_width=axis_stroke)
        for index, (key, item, number, value, notation, _) in enumerate(parsed):
            name = item.get('id') or spec['id'] + '-value-' + hashlib.sha256(key.encode()).hexdigest()[:16]
            item = {**item, 'id': name}
            part = self.group(group, item, 'source_value')
            cy = top + step * index + radius
            line_text(part, item['label'], x, cy + descent, label_size, fill=INK_COLOR)
            if value is None:
                line_text(part, notation, x + width, cy + descent, label_size, fill=TEXT_COLOR, text_anchor='end')
                self.objects[name].update(source_row=number, source_key=key, value_field=value_field, unit=unit,
                                          value=None, displayed_value=notation, status='missing', length=None)
                continue
            length = bar_width * abs(value) / scale_range
            add(part, 'rect', x=x0 if value >= 0 else x0 - length, y=cy - radius,
                width=length, height=radius * 2, fill=ACCENT if value >= 0 else '#985136')
            line_text(part, display_values[index], x + width, cy + descent, label_size, fill=INK_COLOR, text_anchor='end')
            self.objects[name].update(source_row=number, source_key=key, value_field=value_field, unit=unit,
                                      value=value, displayed_value=notation, length=length)
        self.objects[spec['id']].update(source=str(source), sha256=sha256, key_field=key_field, unit_field=unit_field,
                                        unit=unit, baseline=0, scale='linear', value_domain=[low, high])
        return top_gap + step * len(parsed)

    def intervals(self, group, spec, x, y, width, *, text_pt=None):
        key_field, value_field = spec['key_column'], spec['value_column']
        lower_field, upper_field = spec['lower_column'], spec['upper_column']
        kind_field = spec.get('interval_column')
        columns = [key_field, value_field, lower_field, upper_field]
        if len(set(columns)) != len(columns):
            raise ValueError(f'{spec["id"]}: use distinct keys, estimates and interval bounds')
        label = spec['interval_label']
        estimate = spec.get('estimate_label', 'Estimate')
        if any(not isinstance(text, str) or not text.strip() for text in (label, estimate)):
            raise ValueError(f'{spec["id"]}: state what the estimate and reported bounds represent')
        label, estimate = label.strip(), estimate.strip()
        source, parsed = self.measurement_rows(spec, [lower_field, upper_field] + ([kind_field] if kind_field else []))
        unit = spec['unit']
        intervals = []
        incomplete_rows = []
        for key, item, number, value, notation, row in parsed:
            context = f'{spec["id"]}, row {number}'
            raw_lower, raw_upper = row[lower_field].strip(), row[upper_field].strip()
            bottom = finite(raw_lower, context + ' lower bound') if raw_lower else None
            top = finite(raw_upper, context + ' upper bound') if raw_upper else None
            if (bottom is not None and bottom > value) or (top is not None and top < value):
                raise ValueError(f'{context}: bounds must bracket the plotted estimate')
            if kind_field:
                kind = row[kind_field].strip()
                if kind != label and (kind or bottom is not None or top is not None):
                    raise ValueError(f'{context}: interval type does not match {label!r}')
            missing = [field for field, raw in ((lower_field, raw_lower), (upper_field, raw_upper)) if not raw]
            if missing:
                incomplete_rows.append({'source_row': number, 'source_key': key, 'missing_fields': missing})
                self.warnings.append(f'{context}: unreported bound fields {", ".join(missing)}')
            intervals.append((key, item, number, value, notation, bottom, top, row))
        low = min(lower if lower is not None else value for _, _, _, value, _, lower, _, _ in intervals)
        high = max(upper if upper is not None else value for _, _, _, value, _, _, upper, _ in intervals)
        if 'axis_ticks' in spec:
            if not isinstance(spec['axis_ticks'], list):
                raise ValueError(f'{spec["id"]}: axis_ticks must be a list of numbers')
            ticks = [finite(tick, 'interval axis tick') for tick in spec['axis_ticks']]
            if len(ticks) < 2 or any(b <= a for a, b in zip(ticks, ticks[1:])) or ticks[0] > low or ticks[-1] < high:
                raise ValueError(f'{spec["id"]}: increasing axis ticks must cover every estimate and reported bound')
        else:
            if low == high:
                raise ValueError(f'{spec["id"]}: supply axis_ticks spanning the degenerate interval')
            ticks = [low, high]
            if low < 0 < high:
                ticks.insert(1, 0)
        low, high = ticks[0], ticks[-1]
        span = finite(high - low, 'interval scale range', positive=True)

        size = 17 if text_pt is None else text_pt
        words = [f'{notation} [{row[lower_field].strip() or "NA"}, {row[upper_field].strip() or "NA"}]'
                 for _, _, _, _, notation, _, _, row in intervals]
        label_margin = max(width_of(item[1]['label'], size) for item in intervals) + 1.3 * size
        value_margin = max(width_of(text, size) for text in words) + 1.3 * size
        left, right = x + label_margin, x + width - value_margin
        if right - left < size * 5:
            raise LayoutError(f'{spec["id"]}: group and range labels leave too little room for the interval scale')
        axis = [format(tick, '.6g') for tick in ticks]
        if len(set(axis)) != len(axis):
            axis = [str(tick) for tick in ticks]

        def position(value):
            return left + (right - left) * (value - low) / span

        tick_limits = [(position(tick) - width_of(text, size) / 2, position(tick) + width_of(text, size) / 2)
                       for tick, text in zip(ticks, axis)]
        if ('axis_ticks' not in spec and len(ticks) == 3 and
                any(prev[1] + size * .35 > nxt[0] for prev, nxt in zip(tick_limits, tick_limits[1:]))):
            ticks.pop(1)
            axis.pop(1)
            tick_limits.pop(1)
        if (tick_limits[0][0] < x or tick_limits[-1][1] > x + width or
                any(prev[1] + size * .35 > nxt[0] for prev, nxt in zip(tick_limits, tick_limits[1:]))):
            raise LayoutError(f'{spec["id"]}: axis labels are too dense; adjust the axis ticks or panel width')
        legend = f'Point: {estimate} · Whiskers: {label} · {unit}'
        if incomplete_rows:
            legend += ' · NA: unreported limit'
        top = y + text_box(group, legend, x, y, width, size) + size * .30
        step, radius, cap = size * 1.42, size * .24, size * .26
        bottom = top + step * len(intervals)
        if low < 0 < high and 0 in ticks:
            add(group, 'line', x1=position(0), x2=position(0), y1=top, y2=bottom,
                stroke='#869DA5', stroke_width=size * .08, stroke_dasharray=f'{size * .45:g} {size * .25:g}')
        add(group, 'line', x1=left, x2=right, y1=bottom, y2=bottom, stroke=TEXT_COLOR, stroke_width=size * .08)
        for tick, text in zip(ticks, axis):
            tx = position(tick)
            add(group, 'line', x1=tx, x2=tx, y1=bottom, y2=bottom + size * .25, stroke=TEXT_COLOR, stroke_width=size * .08)
            line_text(group, text, tx, bottom + size * 1.30, size, fill=TEXT_COLOR, text_anchor='middle')
        for index, (key, item, number, value, notation, lower, upper, _) in enumerate(intervals):
            name = item.get('id') or spec['id'] + '-value-' + hashlib.sha256(key.encode()).hexdigest()[:16]
            part = self.group(group, {**item, 'id': name}, 'source_interval')
            cy = top + step * (index + .5)
            point = position(value)
            start = position(lower) if lower is not None else None
            end = position(upper) if upper is not None else None
            line_text(part, item['label'], x, cy + size * .31, size, fill=INK_COLOR)
            if start is not None or end is not None:
                left_edge = point if start is None else start
                right_edge = point if end is None else end
                path = [f'M {left_edge:.10g} {cy:.10g} H {right_edge:.10g}']
                path.extend(f'M {bound:.10g} {cy-cap:.10g} V {cy+cap:.10g}' for bound in (start, end) if bound is not None)
                add(part, 'path', d=' '.join(path), fill='none', stroke=INK_COLOR, stroke_width=size * .12)
            add(part, 'circle', cx=point, cy=cy, r=radius, fill=ACCENT, stroke='#FFFFFF', stroke_width=size * .07)
            line_text(part, words[index], x + width, cy + size * .31, size, fill=INK_COLOR, text_anchor='end')
            self.objects[name].update(source_row=number, source_key=key, value_field=value_field, unit=unit,
                                      value=value, displayed_value=notation, bounds=[lower, upper],
                                      interval_label=label, visual_x=[start, point, end])
        self.objects[spec['id']].update(source=str(source), sha256=sha(source), key_field=key_field,
                                        value_field=value_field, lower_field=lower_field, upper_field=upper_field,
                                        unit=unit, unit_field=spec.get('unit_column'), interval_field=kind_field,
                                        interval_label=label, estimate_label=estimate, scale='linear',
                                        value_domain=[low, high], axis_ticks=ticks)
        if incomplete_rows:
            self.objects[spec['id']]['incomplete_rows'] = incomplete_rows
        return bottom - y + size * 1.55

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
        if mode == 'intervals':
            return self.intervals(group, spec, x, y, width)
        if mode == 'svg':
            return self.embedded_svg(group, spec, x, y, width)
        raise ValueError(f'unsupported abstract block kind {mode!r}')


class PublicationPage(Page):
    def __init__(self, spec, directory, floor):
        super().__init__(spec, directory)
        self.floor = floor

    def sequence(self, group, spec, x, y, width):
        steps = spec['steps']
        if not steps:
            raise ValueError(f'{spec["id"]}: provide at least one step')
        size = self.floor
        padding, gap = size / 4, size * 1.25
        cell = (width - gap * (len(steps) - 1)) / len(steps)
        try:
            if cell <= padding * 2:
                raise LayoutError('method step cells are too narrow')
            lines = [wrap(step['label'], cell - padding * 2, size) for step in steps]
            horizontal = True
        except LayoutError:
            cell = width
            lines = [wrap(step['label'], cell - padding * 2, size) for step in steps]
            horizontal = False
        max_height = size * 1.25 * max(map(len, lines)) + padding * 2
        bottom = y
        for index, step in enumerate(steps):
            left = x + index * (cell + gap) if horizontal else x
            top = y if horizontal else bottom + (gap if index else 0)
            height = max_height if horizontal else size * 1.25 * len(lines[index]) + padding * 2
            if index:
                mid_x, mid_y = x + cell / 2, top + height / 2
                path = (f'M{left - gap + 1:g} {mid_y:g} H{left - 1:g}' if horizontal
                        else f'M{mid_x:g} {bottom + 1:g} V{top - 1:g}')
                add(group, 'path', d=path, fill='none', stroke=ACCENT, stroke_width=0.7,
                    marker_end='url(#figure-arrow)')
            tile = self.group(group, step, 'method_step')
            add(tile, 'rect', x=left, y=top, width=cell, height=height, rx=2, fill='#EAF3F1', stroke='#C6D9D5',
                stroke_width=0.45)
            text_box(tile, step['label'], left + padding, top + padding, cell - padding * 2, size, fill=INK_COLOR)
            bottom = top + height
        self.objects[spec['id']]['ordered_steps'] = [step['id'] for step in steps]
        return bottom - y

    def block(self, parent, spec, x, y, width):
        mode = spec['kind']
        if mode not in ('text', 'bars', 'intervals', 'svg'):
            return super().block(parent, spec, x, y, width)
        group = self.group(parent, spec, mode)
        if mode == 'text':
            self.objects[spec['id']]['text'] = spec['text']
            size = finite(spec.get('size_pt', self.floor), 'body size_pt', positive=True)
            return text_box(group, spec['text'], x, y, width, max(size, self.floor))
        if mode == 'bars':
            return self.bars(group, spec, x, y, width, text_pt=self.floor)
        if mode == 'intervals':
            return self.intervals(group, spec, x, y, width, text_pt=self.floor)
        # Imported text can inherit styles and be transformed. Require native labels
        # to certify a point floor without guessing effective sizes.
        asset = {key: value for key, value in spec.items() if key != 'height'}
        if 'height_pt' in asset:
            asset['height'] = asset['height_pt']
        height = self.embedded_svg(group, asset, x, y, width)
        if any(node.tag.split('}')[-1] in ('text', 'textPath', 'tspan') for node in group.iter()):
            raise LayoutError('imported text has no verified point size; supply native editable labels')
        return height

    def panel(self, parent, spec, x, width):
        role = spec['role']
        panel = self.group(parent, spec, role)
        panel.attrib.update({INK + 'groupmode': 'layer', INK + 'label': f'{ROLES[role]} · {spec["title"]}'})
        fill = '#FFFFFF' if role == 'result' else '#EAF3F1' if role == 'conclusion' else '#F4F5F2'
        background = add(panel, 'rect', x=x, y=0, width=width, height=0, rx=2.5, fill=fill,
                         stroke='#D8E1DC' if role == 'result' else 'none', stroke_width=0.45)
        left, content_width = x + 4.5, width - 9
        size = max(7.6 if role == 'result' else 7.2, self.floor)
        y = 1.8 + text_box(panel, spec['title'], left, 1.8, content_width / 1.12, size, fill=INK_COLOR, bold=True) + 0.45
        self.objects[spec['id']].update(role=role, title=spec['title'])
        if not spec['blocks']:
            raise ValueError(f'{spec["id"]}: provide at least one content block')
        for index, block in enumerate(spec['blocks']):
            if index:
                y += 2.4
            try:
                y += self.block(panel, block, left, y, content_width)
            except LayoutError as error:
                raise LayoutError(f'{block["id"]}: {error}') from error
        return panel, background, y + 1.35


def publication_layout(spec, directory, rows, target, first_fraction=0.5):
    width, height, floor = target['width_pt'], target['height_pt'], target['min_text_pt']
    font = spec.get('font', 'DejaVu Sans, sans-serif')
    margin, gap = 5.0, 2.6
    page = PublicationPage(spec, directory, floor)
    svg = ET.Element(SVG + 'svg', {'viewBox': f'0 0 {width:.12g} {height:.12g}',
        'width': f'{target["width_mm"]:.12g}mm', 'height': f'{target["height_mm"]:.12g}mm', 'font-family': font})
    add(svg, 'title', spec['title'])
    defs = add(svg, 'defs')
    arrow = add(defs, 'marker', id='figure-arrow', markerWidth=3.3, markerHeight=3.3, refX=3.2, refY=1.65,
                orient='auto', viewBox='0 0 3.3 3.3', markerUnits='userSpaceOnUse')
    add(arrow, 'path', d='M0 0 L3.3 1.65 L0 3.3 Z', fill=ACCENT)
    header = add(svg, 'g', id='figure-header')
    header.attrib.update({INK + 'groupmode': 'layer', INK + 'label': 'Canvas and heading'})
    add(header, 'rect', x=0, y=0, width=width, height=height, fill='#F4F5F2')
    y = 3.5
    try:
        y += text_box(header, spec['title'], margin + 1, y, width - 2 * (margin + 1),
                      max(10.1, floor), fill=INK_COLOR, bold=True)
        if spec.get('subtitle'):
            y += text_box(header, spec['subtitle'], margin + 1, y, width - 2 * (margin + 1), floor)
    except LayoutError as error:
        raise LayoutError(f'heading: {error}') from error
    y += 2.1
    recorded_rows = []
    for row in rows:
        available = width - margin * 2 - gap * (len(row) - 1)
        fractions = (first_fraction, 1 - first_fraction) if len(row) == 2 else (1,)
        elements = []
        position = margin
        for spec_panel, fraction in zip(row, fractions):
            panel_width = available * fraction
            try:
                elements.append(page.panel(svg, spec_panel, position, panel_width))
            except LayoutError as error:
                raise LayoutError(f'{spec_panel["id"]}: {error}') from error
            position += panel_width + gap
        used = max(item[2] for item in elements)
        for panel, background, _ in elements:
            panel.set('transform', f'translate(0,{y:.12g})')
            background.set('height', str(used))
        recorded_rows.append({'sections': [panel['id'] for panel in row], 'y_pt': y, 'height_pt': used,
                              'width_fractions': fractions})
        y += used + gap
    return svg, page, recorded_rows, y - gap + margin


def compose_publication(spec, directory, sections, gaps):
    dimensions = spec['publication']
    width_mm = finite(dimensions['width_mm'], 'publication.width_mm', positive=True)
    height_mm = finite(dimensions['height_mm'], 'publication.height_mm', positive=True)
    floor = finite(dimensions['min_text_pt'], 'publication.min_text_pt', positive=True)
    target = {'width_mm': width_mm, 'height_mm': height_mm, 'min_text_pt': floor,
              'width_pt': width_mm * 72 / 25.4, 'height_pt': height_mm * 72 / 25.4}
    paired_roles = [item['role'] for item in sections[:2]] == ['question', 'method']
    solo = [[item] for item in sections]
    candidates = []
    if paired_roles:
        paired = [sections[:2], *solo[2:]]
        candidates.extend((f'paired-introduction-{fraction:.2f}', paired, fraction)
                          for fraction in (0.50, 0.45, 0.55, 0.43, 0.57))
    candidates.append(('single-stack', solo, 1.0))
    failures = []
    ids = [item['id'] for item in sections]
    for name, rows, fraction in candidates:
        try:
            svg, page, placements, required = publication_layout(spec, directory, rows, target, fraction)
        except LayoutError as error:
            failures.append({'layout': name, 'reason': str(error)})
            continue
        if required > target['height_pt']:
            clipped = [section for row in placements if row['y_pt'] + row['height_pt'] > target['height_pt'] - 5
                       for section in row['sections']]
            failures.append({'layout': name, 'reason': 'height budget exceeded',
                             'required_height_mm': required * 25.4 / 72, 'outside_budget': clipped})
            continue
        audit = {'version': '1.1.0', 'status': 'partial' if gaps or page.warnings else 'complete',
                 'reading_order': ids, 'missing_roles': gaps, 'evidence': page.evidence,
                 'objects': page.objects, 'warnings': page.warnings,
                 'publication': {**target, 'layout': name, 'rows': placements,
                                 'required_height_mm': required * 25.4 / 72, 'earlier_layouts': failures,
                                 'export_review': 'pending'}}
        return svg, audit
    return None, {'version': '1.1.0', 'status': 'partial', 'reading_order': [], 'unplaced': ids,
                  'objects': {}, 'evidence': spec['evidence'], 'missing_roles': gaps,
                  'publication': {**target, 'attempted_layouts': failures},
                  'warnings': ['No complete figure fits the available size at the requested point floor.']}


def compose(spec, directory):
    sections = spec['sections']
    roles = [row['role'] for row in sections]
    if not sections or roles != [role for role in ROLES if role in roles]:
        raise ValueError('provide one or more distinct sections in question, method, result, conclusion order')
    gaps = spec.get('missing_roles', {})
    if set(gaps) != set(ROLES) - set(roles) or any(not isinstance(reason, str) or not reason.strip() for reason in gaps.values()):
        raise ValueError('identify the reason for each missing role in missing_roles')
    if 'publication' in spec:
        return compose_publication(spec, directory, sections, gaps)
    page = Page(spec, directory)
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
    row_space = height - top - margin - (rows - 1) * gap
    panel_h = row_space / rows
    if panel_w < 160 or panel_h < 95:
        raise ValueError('canvas does not leave enough space for the requested section layout')
    fit_rows = spec.get('fit_rows', False)
    if type(fit_rows) is not bool:
        raise ValueError('fit_rows must be true or false')
    required_heights = [95] * rows
    placed = []
    for index, spec_panel in enumerate(sections):
        x = margin + index % columns * (panel_w + gap)
        row = index // columns
        y = 0 if fit_rows else top + row * (panel_h + gap)
        panel = page.group(svg, spec_panel, spec_panel['role'])
        panel.attrib.update({INK + 'groupmode': 'layer', INK + 'label': f'{ROLES[spec_panel["role"]]} · {spec_panel["title"]}'})
        panel_background = add(panel, 'rect', x=x, y=y, width=panel_w, height=panel_h, rx=9, fill='#FFFFFF', stroke='#D8E1DC')
        w = panel_w - 2 * inset
        role = ROLES[spec_panel['role']]
        line_text(panel, role, x + inset, y + 26, 16, fill=ACCENT, font_weight='bold')
        current = y + 34 + text_box(panel, spec_panel['title'], x + inset, y + 34, w, 24, fill=INK_COLOR, bold=True) + 10
        page.objects[spec_panel['id']].update(role=spec_panel['role'], title=spec_panel['title'])
        if not spec_panel['blocks']:
            raise ValueError(f'{spec_panel["id"]}: provide at least one content block')
        for block in spec_panel['blocks']:
            current += page.block(panel, block, x + inset, current, w) + 12
        required = current - 12 - y + inset
        if fit_rows:
            required_heights[row] = max(required_heights[row], required)
            placed.append((row, panel, panel_background))
        elif current - 12 > y + panel_h - inset:
            raise ValueError(f'{spec_panel["id"]}: content exceeds its panel; shorten labels or expand the canvas')
    audit = {'version': '1.0.0', 'reading_order': [panel['id'] for panel in sections], 'missing_roles': gaps,
             'evidence': page.evidence, 'objects': page.objects, 'warnings': page.warnings}
    if any(item.get('incomplete_rows') for item in page.objects.values()):
        audit['status'] = 'partial'
    if fit_rows:
        free_height = row_space - sum(required_heights)
        if free_height < 0:
            raise ValueError('content exceeds the fixed canvas even after fitting rows')
        heights = ([panel_h] * rows if max(required_heights) <= panel_h else
                   [needed + free_height / rows for needed in required_heights])
        offsets = [top]
        for row_height in heights[:-1]:
            offsets.append(offsets[-1] + row_height + gap)
        for row, panel, panel_background in placed:
            panel.set('transform', f'translate(0,{offsets[row]:.10g})')
            panel_background.set('height', str(heights[row]))
        audit['row_layout'] = {'height': heights, 'top': offsets, 'required_height': required_heights}
    return svg, audit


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
        args.audit.parent.mkdir(parents=True, exist_ok=True)
        if graph is None:
            args.audit.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            parser.exit(2, f'abstract: no figure fits the publication constraints; see {args.audit}\n')
        args.svg.parent.mkdir(parents=True, exist_ok=True)
        ET.indent(graph, space='  ')
        ET.ElementTree(graph).write(args.svg, encoding='utf-8', xml_declaration=True)
        args.audit.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'svg': str(args.svg), 'warnings': audit['warnings']}, ensure_ascii=True))
    except (OSError, KeyError, TypeError, ValueError, ET.ParseError, csv.Error) as error:
        parser.exit(2, f'abstract: {error}\n')


if __name__ == '__main__':
    main()
