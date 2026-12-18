"""Trusted Stage 2 validation: literal evidence, declarative transforms and measurements."""
import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

VERSION = 'stage2-validation-v2'
CARDINALITIES = ('one-to-one', 'one-to-many', 'many-to-one', 'many-to-many')


class InvalidDiscovery(ValueError):
    pass


def evidence_text(content):
    if isinstance(content, dict) and 'text' in content:
        if not isinstance(content['text'],str):
            raise InvalidDiscovery('Captured document text is not a string')
        return content['text']
    return json.dumps(content, ensure_ascii=False, separators=(',', ':'))


def json_pointer(content, pointer):
    if not pointer.startswith('/'):
        raise InvalidDiscovery('JSON pointer must address an observed field')
    value = content
    try:
        for part in pointer[1:].split('/'):
            if re.search(r'~(?![01])',part):
                raise InvalidDiscovery('Invalid JSON pointer escape')
            part = part.replace('~1', '/').replace('~0', '~')
            if isinstance(value,list):
                if not re.fullmatch(r'0|[1-9]\d*',part):
                    raise InvalidDiscovery('Invalid JSON pointer array index')
                value=value[int(part)]
            else:
                value=value[part]
    except (KeyError, IndexError, TypeError, ValueError):
        raise InvalidDiscovery('JSON pointer does not resolve') from None
    return value


def validate_finding(finding, evidence):
    quote = finding.source_quote
    pointer = getattr(finding, 'evidence_pointer', None)
    if quote is not None:
        if not quote.strip() or quote not in evidence_text(evidence.observed_content):
            raise InvalidDiscovery('quote_not_in_source')
    elif not pointer:
        raise InvalidDiscovery('Missing verbatim quote or structured evidence pointer')
    if pointer:
        if evidence.locator.kind == 'pdf_page':
            raise InvalidDiscovery('PDF interpretations require verbatim page evidence')
        json_pointer(evidence.observed_content, pointer)
    if re.search(r'\b(range|total|distinct|count|exactly|all|only)\b', finding.statement, re.I):
        if evidence.evidence_type not in ('profile', 'event_profile', 'overlap'):
            raise InvalidDiscovery('aggregate_claim_requires_measured_scope')
    return {'classification': 'agent_interpretation', 'evidence_id': evidence.evidence_id,
            'verbatim_quote': quote, 'structured_pointer': pointer,
            'interpretation': finding.statement, 'uncertainty': finding.uncertainty}


NUMBER = re.compile(r'(?<![\w.,])[-+]?\$?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![\w.,])')
DATE = re.compile(r'\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}|[A-Za-z]+ \d{1,2}, \d{4}|\d{8})\b')


def decimal_value(raw):
    if not NUMBER.fullmatch(raw.strip()):
        raise InvalidDiscovery('Invalid decimal formatting')
    result = Decimal(raw.strip().replace('$', '').replace(',', ''))
    if not result.is_finite():
        raise InvalidDiscovery('Nonfinite decimal')
    return result


def date_value(raw):
    for pattern in ('%Y-%m-%d', '%m/%d/%Y', '%b %d, %Y', '%B %d, %Y', '%Y%m%d'):
        try:
            return datetime.strptime(raw.strip(), pattern).date().isoformat()
        except ValueError:
            pass
    raise InvalidDiscovery('Unsupported date format')


def validated_field(field, evidence):
    """Prove every transformed value against exact source spans, not model arithmetic."""
    text = evidence_text(evidence.observed_content)
    quote = field.source_quote
    if field.value_type not in ('text','decimal','date','unknown') or not isinstance(field.raw_value,str):
        raise InvalidDiscovery('Invalid extracted value type')
    if not isinstance(quote,str):
        raise InvalidDiscovery('Document source quote must be text')
    if evidence.locator.kind != 'pdf_page' or not quote or quote not in text:
        raise InvalidDiscovery('Document extraction requires an exact page quote')
    occurrences = [m.start() for m in re.finditer(re.escape(quote), text)]
    if len(occurrences) != 1:
        raise InvalidDiscovery('Ambiguous source quote location')
    offset = occurrences[0]
    raw_values = getattr(field,'raw_values',[]) or []
    if not isinstance(raw_values,list) or any(not isinstance(v,str) for v in raw_values):
        raise InvalidDiscovery('Values must be a bounded list of source strings')
    requested = list(raw_values)
    if not requested:
        requested = [field.raw_value]
        # Legacy multi-value proposals may be recovered only when EVERY member
        # is independently found as a complete source token in the exact quote.
        if field.value_type == 'text' and field.raw_value not in quote:
            requested = [part.strip() for part in field.raw_value.split(',')]
            if len(requested) < 2:
                raise InvalidDiscovery('Text value is absent from source quote')
    if not 1 <= len(requested) <= 20 or any(not v for v in requested):
        raise InvalidDiscovery('Invalid bounded value list')
    transformations = []
    for raw in requested:
        if field.value_type == 'decimal':
            expected = decimal_value(raw)
            matches = [m for m in NUMBER.finditer(quote) if decimal_value(m.group()) == expected]
            operation = 'decimal_us_v1'
        elif field.value_type == 'date':
            expected = date_value(raw)
            matches = []
            for m in DATE.finditer(quote):
                try:
                    if date_value(m.group()) == expected:
                        matches.append(m)
                except InvalidDiscovery:
                    pass
            operation = 'date_iso_v1'
        else:
            pattern = (r'(?<!\w)' if raw[0].isalnum() else '') + re.escape(raw) + (r'(?!\w)' if raw[-1].isalnum() else '')
            matches = list(re.finditer(pattern, quote))
            operation = 'unknown_v1' if field.value_type == 'unknown' else 'identity_v1'
        if len(matches) != 1:
            raise InvalidDiscovery('Missing or ambiguous source value')
        match = matches[0]
        source = match.group()
        output = (str(decimal_value(source)) if field.value_type == 'decimal' else
                  date_value(source) if field.value_type == 'date' else
                  None if field.value_type == 'unknown' else source)
        transformations.append(dict(operation=operation, source_value=source,
            start=offset + match.start(), end=offset + match.end(), output=output))
    spans = [(t['start'], t['end']) for t in transformations]
    if len(set(spans)) != len(spans):
        raise InvalidDiscovery('Duplicate source values in list')
    if any(a < d and c < b for index,(a,b) in enumerate(spans) for c,d in spans[index+1:]):
        raise InvalidDiscovery('Overlapping source spans in list')
    outputs = [t['output'] for t in transformations]
    sources = [t['source_value'] for t in transformations]
    return dict(agent_reported_value=field.raw_value, raw_value=sources[0] if len(sources) == 1 else sources,
        raw_values=sources, normalized_value=outputs[0] if len(outputs) == 1 else outputs,
        value_type=field.value_type, source_quote=quote, quote_start=offset,
        transformations=transformations, evidence_id=evidence.evidence_id,
        uncertainty=field.uncertainty, classification='inferred_attribute', status='proposed')


def measured_cardinality(observation):
    return ('one' if observation['left_unique'] else 'many') + '-to-' + ('one' if observation['right_unique'] else 'many')


def cardinality_claims(label):
    text = label.lower()
    matches=re.finditer(r'\b(one|many|1|n|m)\s*(?:-to-|to|:|→)\s*(one|many|1|n|m)\b',text)
    return {('-to-'.join('one' if v in ('one','1') else 'many' for v in m.groups())) for m in matches}


def validate_relationship(candidate, records):
    """Recompute cited overlaps from the persisted source rows, including event filters."""
    measured = []
    for evidence_id in candidate.evidence_ids:
        evidence = records.get(evidence_id)
        if evidence is None or evidence.get('evidence_type') != 'overlap':
            continue
        obs = evidence['observed_content']
        assets = {v['physical_name']: v for v in records.values() if 'physical_type' in v}
        try:
            left, right = assets[obs['left']], assets[obs['right']]
            def observed_rows(asset):
                rows = {}
                for r in records.values():
                    if r.get('asset_id') != asset['asset_id'] or r.get('evidence_type') != 'record':
                        continue
                    locator = json.dumps(r['locator'], sort_keys=True)
                    if locator in rows and rows[locator] != r['observed_content']:
                        raise InvalidDiscovery('Contradictory observations at the same source locator')
                    rows[locator] = r['observed_content']
                return list(rows.values())
            left_rows = observed_rows(left)
            right_rows = observed_rows(right)
            if len(left_rows) != left['record_count'] or len(right_rows) != right['record_count']:
                raise InvalidDiscovery('Incomplete measurement source coverage')
            scope = obs.get('event_scope')
            if scope:
                left_rows = [r for r in left_rows if str(r[scope['column']]) == scope['value']]
            x = [str(r[obs['left_column']]) for r in left_rows if r[obs['left_column']] not in (None, '')]
            y = [str(r[obs['right_column']]) for r in right_rows if r[obs['right_column']] not in (None, '')]
            actual = dict(left_distinct=len(set(x)), right_distinct=len(set(y)), shared_distinct=len(set(x) & set(y)),
                left_rows=len(x), right_rows=len(y), matched_left_rows=sum(v in set(y) for v in x),
                left_unique=len(x) == len(set(x)), right_unique=len(y) == len(set(y)))
            if any(obs.get(k) != value for k, value in actual.items()) or not actual['shared_distinct']:
                raise InvalidDiscovery('Overlap differs from source-row measurements')
        except (KeyError, TypeError):
            raise InvalidDiscovery('Invalid overlap proof') from None
        expected = measured_cardinality(actual)
        endpoints = (candidate.from_reference, candidate.to_reference)
        if endpoints == (left['asset_id'], right['asset_id']):
            pass
        elif endpoints == (right['asset_id'], left['asset_id']):
            expected = '-to-'.join(reversed(expected.split('-to-')))
        else:
            raise InvalidDiscovery('Relationship endpoints disagree with measured evidence')
        measured.append(dict(cardinality=expected, evidence_id=evidence_id, event_scope=scope,
            coverage=actual, classification='measured_structural_overlap'))
    if not measured:
        raise InvalidDiscovery('No deterministic relationship measurement')
    expected = {m['cardinality'] for m in measured}
    claims = cardinality_claims(candidate.relationship_type)
    if candidate.cardinality != 'unknown':
        claims.add(candidate.cardinality)
    if len(expected) != 1 or (claims and (len(claims) != 1 or claims != expected)):
        raise InvalidDiscovery('Cardinality claim contradicts or overstates deterministic evidence')
    return dict(measured_cardinality=next(iter(expected)), measurements=measured,
                semantic_status='unapproved', uncertainty=candidate.confidence_rationale)
