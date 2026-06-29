import csv
import datetime
import itertools
import decimal
import enum
import typing
import uuid
import pathlib
import os

from libs.binance_export import (
  write_binance_export_file,
  init_binance_export_typed_parts,
  extract_typed_parts_from_binance_transaction_export,
  extract_deposit_buys_from_binance_deposit_buy_history_file,
  extract_staking_from_liquid_swap_staking_history_file,
  extract_all_from_binance_export_file,
)
from libs.coinbase_export import (
  init_coinbase_export_typed_parts,
  extract_all_from_coinbase_pro_account_report,
  extract_all_from_coinbase_transaction_export,
)
from libs.cryptocom_export import extract_all_from_crypto_com_crypto_transaction_export
from libs.calculate_tax_report import calculate_tax_report
from libs.generic_transactions import match_unknown_sends_and_receives
from libs.utils import (
  save_transactions_to_file,
  load_transactions_from_file,
)


decimal.getcontext().prec = 100
TRANSFER_TIMEDELTA_SLIP = datetime.timedelta(minutes=60)

DEFAULT_OUTPUT_DIRECTORY = os.path.normpath("./calc-output")

def collect_transactions_from_known_sources_example():
  manual_additions_file = "./history-data/manual-additions.json"

  binance_transaction_file = "./history-data/binance/transaction-export/binance-transaction-export-2021-01-01-2022-12-31.csv"
  binance_deposit_buy_file = "./history-data/binance/buy-crypto-history/Export Buy Crypto History 2021-01-01-2022-12-31.csv"
  binance_liquid_swap_file = "./history-data/binance/liquid-swap/binance_liquid_swap_2021-01-01_2022-12-31.csv"
  binance_leftovers_file = os.path.join(DEFAULT_OUTPUT_DIRECTORY, "out-binance-raw-data-left-after-extractions.csv")

  coinbase_transactions_file = "./history-data/coinbase/coinbase_transactions_2021-01-01-2022-12-31.csv"
  coinbase_pro_transactions_file = "./history-data/coinbase/coinbase_pro_account_2021.csv"

  crypto_com_crypto_transactions_file = "./history-data/cryptocom/cryptocom_crypto_2021-01-01-2022-12-31.csv"
  
  fiat_wallet_id = "fiat_wallet"
  binance_spot_wallet_id = "binance_spot"
  binance_futures_wallet_id = "binance_usd_m_futures"
  binance_funding_wallet_id = "binance_funding"
  coinbase_wallet_id = "coinbase"
  coinbase_pro_wallet_id = "coinbase_pro"
  crypto_com_wallet_id = "crypto_com"

  binance_typed_parts = init_binance_export_typed_parts()
  binance_typed_parts = extract_typed_parts_from_binance_transaction_export(binance_typed_parts, binance_transaction_file)
  binance_typed_parts = extract_deposit_buys_from_binance_deposit_buy_history_file(binance_typed_parts, binance_deposit_buy_file)
  binance_typed_parts = extract_staking_from_liquid_swap_staking_history_file(binance_typed_parts, binance_liquid_swap_file)
  write_binance_export_file(binance_leftovers_file, binance_typed_parts['all_rest'])
  
  binance_transactions = extract_all_from_binance_export_file(
    binance_typed_parts,
    binance_spot_id= binance_spot_wallet_id,
    binance_usd_m_futures_id= binance_futures_wallet_id,
    fiat_wallet_id= fiat_wallet_id,
    binance_funding_wallet_id= binance_funding_wallet_id
  )

  coinbase_parts = init_coinbase_export_typed_parts()
  coinbase_parts = extract_all_from_coinbase_transaction_export(
    coinbase_parts,
    coinbase_transactions_file,
    wallet_id=coinbase_wallet_id,
    fiat_wallet_id=fiat_wallet_id,
    coinbase_pro_wallet_id=coinbase_pro_wallet_id
  )
  coinbase_transactions = []
  for key in coinbase_parts:
    coinbase_transactions.extend(coinbase_parts[key])
  
  coinbase_pro_transactions = extract_all_from_coinbase_pro_account_report(
    coinbase_pro_transactions_file,
    coinbase_pro_wallet_id=coinbase_pro_wallet_id,
  )

  crypto_com_transactions = extract_all_from_crypto_com_crypto_transaction_export(
    crypto_com_crypto_transactions_file,
    crypto_com_wallet_id=crypto_com_wallet_id,
    fiat_wallet_id=fiat_wallet_id,
  )

  manual_additions_transactions = load_transactions_from_file(manual_additions_file)

  all_transactions = [
    *binance_transactions,
    *coinbase_transactions,
    *coinbase_pro_transactions,
    *crypto_com_transactions,
    *manual_additions_transactions,
  ]
  all_transactions.sort(key=lambda x: x.UTC_Time)

  print("Total transactions:", len(all_transactions))

  all_transactions, matched_transfers, unknown_after_match = match_unknown_sends_and_receives(all_transactions, transfer_timedelta_slip=TRANSFER_TIMEDELTA_SLIP)
  print(len(all_transactions), len(matched_transfers), len(unknown_after_match))

  for tr in unknown_after_match:
    print(
      "WARN: UNMATCHED; needs more info:",
      tr.UTC_Time,
      tr.type,
      f"{tr.sent}" if tr.sent is not None else "",
      f"{tr.received}" if tr.received is not None else "",
      tr.sent_wallet_id,
      tr.received_wallet_id,
    )
  for [matched, send, receive] in matched_transfers:
    print("Match:", matched.type, matched.sent, matched.received, send.UTC_Time, receive.UTC_Time)

  return all_transactions, unknown_after_match


if __name__ == "__main__":
  pathlib.Path(DEFAULT_OUTPUT_DIRECTORY).mkdir(parents=True, exist_ok=True)

  name = "example"
  collect = True
  calculate = True

  if collect:
    all_transactions, unknown_after_match = collect_transactions_from_known_sources_example()
    save_transactions_to_file(all_transactions, f"{DEFAULT_OUTPUT_DIRECTORY}/all_transactions_{name}.zip")
    save_transactions_to_file(unknown_after_match, f"{DEFAULT_OUTPUT_DIRECTORY}/unknown_after_match_{name}.zip")

  all_transactions = load_transactions_from_file(f"{DEFAULT_OUTPUT_DIRECTORY}/all_transactions_{name}.zip")
  unknown_after_match = load_transactions_from_file(f"{DEFAULT_OUTPUT_DIRECTORY}/unknown_after_match_{name}.zip")
  report_language = "fi"

  if calculate:
    calculate_tax_report(
      all_transactions,
      DEFAULT_OUTPUT_DIRECTORY,
      report_begin_date=datetime.datetime.fromisoformat("2021-01-01T00:00+02:00"),
      report_end_date=datetime.datetime.fromisoformat("2022-01-01T00:00+02:00"),
      tax_report_file_name=f"tax_report_2021_{name}.csv",
      report_language=report_language,
    )
    calculate_tax_report(
      all_transactions,
      DEFAULT_OUTPUT_DIRECTORY,
      report_begin_date=datetime.datetime.fromisoformat("2022-01-01T00:00+02:00"),
      report_end_date=datetime.datetime.fromisoformat("2023-01-01T00:00+02:00"),
      tax_report_file_name=f"tax_report_2022_{name}.csv",
      report_language=report_language,
    )
