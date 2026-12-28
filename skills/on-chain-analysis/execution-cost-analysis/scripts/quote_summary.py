"""Summarize a live quote snapshot or a timestamped quote-only export from a provider CLI."""
import argparse
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from router_quotes import normalize_jupiter, normalize_kyber
from skill_inputs import read_input


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('primary', help='Aleph quote snapshot path, inline result or provider JSON file.')
    parser.add_argument('--provider', choices=['KyberSwap', 'Jupiter'], help='Source of an external JSON file.')
    parser.add_argument('--params', help='Original Aleph-style query parameters for the external quote.')
    parser.add_argument('--observed-at', help='Original observation timestamp with timezone.')
    args = parser.parse_args()
    if args.provider:
        if not args.params or not args.observed_at or datetime.fromisoformat(args.observed_at.replace('Z', '+00:00')).tzinfo is None:
            parser.error('External quotes require original --params and a timezone-aware --observed-at.')
        normalize = normalize_kyber if args.provider == 'KyberSwap' else normalize_jupiter
        row, = normalize(json.loads(args.params), json.loads(Path(args.primary).read_text()))['quotes']
        row['observed_at'] = args.observed_at
        source = 'external'
    else:
        if args.params or args.observed_at:
            parser.error('Use --provider with external observations.')
        snapshot = read_input(args.primary)
        providers = {'onchain:quotes:evm_exact_input': 'KyberSwap', 'onchain:quotes:solana_exact_input': 'Jupiter'}
        row, = snapshot['result']['quotes']
        if providers.get(snapshot['dataset_id']) != row['provider']:
            raise ValueError('Expected an Aleph execution quote with a matching provider.')
        source = 'aleph'
    summary = {key: row[key] for key in ('provider', 'network', 'observed_at', 'token_in', 'token_out',
                                         'amount_in_raw', 'amount_out_raw')}
    summary.update(source=source, gas_usd=row.get('gas_usd'), min_out_raw=row.get('min_out_raw'))
    if row.get('input_usd') is not None and row.get('output_usd') is not None:
        summary['quoted_usd_difference'] = str(Decimal(str(row['input_usd'])) - Decimal(str(row['output_usd'])))
    print(json.dumps(summary, allow_nan=False))


if __name__ == '__main__':
    main()
