import csv
import re
import decimal
import typing
import json

from libs.generic_transactions import GLOBAL_FIAT_SYMBOLS, GLOBAL_FIAT_TICKERS, AssetType, CryptoAsset, CryptoPlatform, FiatAsset, Transaction, TransactionType, get_id
from libs.utils import coinbaseformat_to_tz_aware, isoformat_to_tz_aware, parse_prefixed_fiat_str
from libs.binance_price_history import get_EUR_price_for_coin


def init_coinbase_export_typed_parts():
  parts = {
    'buy': [],
    'convert': [],
    'deposit': [],
    'send': [],
    'reward': [],
    'receive': [],
    'exchange_deposit': [],
    'exchange_withdrawal': [],
    'withdrawal': [],
  }
  return parts


class CoinbaseTransactionType:
  Buy = "Buy"
  Convert = "Convert"
  Deposit = "Deposit"
  Send = "Send"
  Receive = "Receive"
  ExchangeDeposit = "Exchange Deposit" # transfer from coinbase to coinbase pro(=GDAX)
  ExchangeWithdrawal = "Exchange Withdrawal" # transfer from coinbase pro to coinbase
  Withdrawal = "Withdrawal"
  ProWithdrawal = "Pro Withdrawal" # transfer from coinbase pro to coinbase


COINBASE_TRANSACTION_EXPORT_DICT_KEYS = [
  'ID', # transaction id as string
  'Timestamp', # in format '2021-03-14 12:55:06 UTC'
  'Transaction Type', # 'Convert'
  'Asset', # 'CVC'
  'Quantity Transacted', # '32.20122911'
  'Price Currency', # 'EUR'
  'Price at Transaction', # '€0.4261900638'
  'Subtotal', # '€10.97663'
  'Total (inclusive of fees and/or spread)', # '€11.06304',
  'Fees and/or Spread', # '€0.0864075396588'
  'Notes' # 'Converted 32.20122911 CVC to 10.619809 ALGO'
]
# extended with UTC_Time


class CoinbaseProExportType:
  Deposit = "deposit" # ignored, since they are included in normal coinbase transaction export
  Withdrawal = "withdrawal" # ignored, since they are included in normal coinbase transaction export
  Match = "match" # for each trade, 2 matches and one fee
  Fee = "fee" # for each trade, 2 matches and one fee


# Coinbase pro has been closed in 2023, nothing from 2023 onwards.
COINBASE_PRO_TRANSACTION_EXPORT_DICT_KEYS = [
  "portfolio", # 'default'
  "type", # 'match'
  "time", # in format '2021-03-14T12:55:06Z'
  "amount", # '-350.3000000000000000'
  "balance", # '8.8000000000000000'
  "amount/balance unit", # 'USDT'
  "transfer id", # on deposit and withdrawal: '12345678-9abc-def1-2345-6789abcdef12'
  "trade id", # on match/fee: '123456'
  "order id" # on match/fee: '01234567-89ab-cdef-0123-456789abcdef'
]
# extended with UTC_Time and Asset


def extract_all_from_coinbase_pro_account_report(raw_data_csv_name, coinbase_pro_wallet_id="coinbase_pro_wallet"):
  coinbase_pro_transactions_by_trade_id = {}
  with open(raw_data_csv_name, 'r', encoding="utf8") as raw_data_file:
    for coinbase_pro_dict in csv.DictReader(raw_data_file):
      if len([key for key in COINBASE_PRO_TRANSACTION_EXPORT_DICT_KEYS if key not in coinbase_pro_dict]) > 0:
        raise Exception("Unknown coinbase pro export format: "+ json.dumps(coinbase_pro_dict))
      coinbase_pro_dict['UTC_Time'] = isoformat_to_tz_aware(coinbase_pro_dict['time'])
      if coinbase_pro_dict['type'] in [CoinbaseProExportType.Deposit, CoinbaseProExportType.Withdrawal]:
        # included in the normal coinbase export, so ignore these
        continue
      ticker = coinbase_pro_dict['amount/balance unit']
      amount = decimal.Decimal(coinbase_pro_dict['amount'])
      if ticker in GLOBAL_FIAT_TICKERS:
        coinbase_pro_dict['Asset'] = FiatAsset(ticker, amount)
      else:
        coinbase_pro_dict['Asset'] = CryptoAsset(ticker, amount, CryptoPlatform.Coinbase)
      if coinbase_pro_dict['type'] == CoinbaseProExportType.Match:
        if coinbase_pro_dict['trade id'].strip() == "":
          raise Exception("Coinbase pro export match: empty trade id")
        trade = coinbase_pro_transactions_by_trade_id.setdefault(
          coinbase_pro_dict['trade id'],
          {"sent": None, "received": None, "fee": None}
        )
        if amount < decimal.Decimal('0'):
          if trade['sent'] is not None:
            raise Exception("Coinbase pro match: multiple sends for Trade id: " + coinbase_pro_dict['trade id'])
          trade['sent'] = coinbase_pro_dict
        else:
          if trade['received'] is not None:
            raise Exception("Coinbase pro match: multiple receives for Trade id: " + coinbase_pro_dict['trade id'])
          trade['received'] = coinbase_pro_dict
      elif coinbase_pro_dict['type'] == CoinbaseProExportType.Fee:
        if coinbase_pro_dict['trade id'].strip() == "":
          raise Exception("Coinbase pro export fee: empty trade id")
        trade = coinbase_pro_transactions_by_trade_id.setdefault(
          coinbase_pro_dict['trade id'],
          {"sent": None, "received": None, "fee": None}
        )

        if amount > decimal.Decimal('0'):
          raise Exception("Coinbase pro fee: positive amount: " + str(coinbase_pro_dict))
        if trade['fee'] is not None:
          raise Exception("Coinbase pro match: multiple fees for Trade id: " + coinbase_pro_dict['trade id'])
        trade['fee'] = coinbase_pro_dict
      else:
        raise Exception("Coinbase pro export: type not implemented: " + str(coinbase_pro_dict))

  transactions = []
  for trade in coinbase_pro_transactions_by_trade_id.values():
    sent_tr = trade['sent']
    sent = abs(trade['sent']['Asset'])
    received = abs(trade['received']['Asset'])
    fee = abs(trade['fee']['Asset'])

    sent_net_worth = get_EUR_price_for_coin(sent_tr['UTC_Time'], sent.coin, sent.value)
    received_net_worth = get_EUR_price_for_coin(sent_tr['UTC_Time'], received.coin, received.value)
    fee_net_worth = get_EUR_price_for_coin(sent_tr['UTC_Time'], fee.coin, fee.value)

    transaction = Transaction(
      id=get_id(),
      type= (
        TransactionType.Trade 
        if sent.type == AssetType.Crypto and received.type == AssetType.Crypto 
        else (TransactionType.Buy 
              if sent.type == AssetType.Fiat
              else TransactionType.Sell)
      ),
      UTC_Time=sent_tr['UTC_Time'],
      source_time_string=sent_tr['time'],
      source_transaction_id=sent_tr['trade id'],
      source_transaction_note=['order id'],
      remark="Coinbase pro trade",
      sent=sent,
      sent_net_worth=sent_net_worth if sent_net_worth is not None else received_net_worth,
      sent_wallet_id=coinbase_pro_wallet_id,
      received=received,
      received_net_worth=received_net_worth if received_net_worth is not None else sent_net_worth,
      received_wallet_id=coinbase_pro_wallet_id,
      fee=fee,
      fee_net_worth=fee_net_worth,
      fee_wallet_id=coinbase_pro_wallet_id,
    )
    transactions.append(transaction)
  return transactions


def extract_coinbase_buy_transaction(coinbase_export_dict, wallet_id, fiat_wallet_id):
  if coinbase_export_dict['Asset'] in GLOBAL_FIAT_TICKERS:
    raise Exception("Coinbase buy: fiat as 'Asset': " + str(coinbase_export_dict))

  sent = parse_prefixed_fiat_str(coinbase_export_dict['Subtotal'])
  sent_net_worth = sent

  received = CryptoAsset(coinbase_export_dict['Asset'], decimal.Decimal(coinbase_export_dict['Quantity Transacted']), CryptoPlatform.Coinbase)
  received_net_worth = parse_prefixed_fiat_str(coinbase_export_dict['Price at Transaction'])
  received_net_worth.value = received_net_worth.value * received.value

  fees = parse_prefixed_fiat_str(coinbase_export_dict['Total (inclusive of fees and/or spread)']) - sent
  fees_net_worth = fees


  transaction = Transaction(
    id=get_id(),
    type=TransactionType.Buy,
    UTC_Time=coinbase_export_dict['UTC_Time'],
    source_time_string=coinbase_export_dict['Timestamp'],
    source_transaction_note=coinbase_export_dict['Notes'],
    source_transaction_id=coinbase_export_dict['ID'],
    remark="coinbase fiat buy",
    sent=sent,
    sent_net_worth= sent_net_worth,
    sent_wallet_id= fiat_wallet_id,
    received= received,
    received_net_worth= received_net_worth,
    received_wallet_id= wallet_id,
    fee= fees,
    fee_net_worth= fees_net_worth,
    fee_wallet_id= fiat_wallet_id
  )
  return transaction


def extract_coinbase_convert_transaction(coinbase_export_dict, wallet_id, fiat_wallet_id):
  if coinbase_export_dict['Asset'] in GLOBAL_FIAT_TICKERS:
    raise Exception("Coinbase convert: fiat as 'Asset': " + str(coinbase_export_dict))
  convert_string_regex = "^Converted (\\d+\\.?\\d*) (\\w+) to (\\d+\\.?\\d*) (\\w+)$"
  matched = re.match(convert_string_regex,coinbase_export_dict['Notes'])
  if matched is None:
    raise Exception("Coinbase convert: unknown Notes format: " + coinbase_export_dict['Notes'])

  sent = CryptoAsset(matched.group(2), decimal.Decimal(matched.group(1)), CryptoPlatform.Coinbase)
  sent_net_worth = parse_prefixed_fiat_str(coinbase_export_dict['Price at Transaction'])
  sent_net_worth.value = sent_net_worth.value * sent.value

  received = CryptoAsset(matched.group(4), decimal.Decimal(matched.group(3)), CryptoPlatform.Coinbase)
  total = parse_prefixed_fiat_str(coinbase_export_dict['Total (inclusive of fees and/or spread)'])
  received_net_worth = total # this is the best quess, as the subtotal/fees can be all over the place

  fees = FiatAsset("EUR", decimal.Decimal('0'))
  fees_net_worth = fees

  transaction = Transaction(
    id=get_id(),
    type=TransactionType.Trade,
    UTC_Time=coinbase_export_dict['UTC_Time'],
    source_time_string=coinbase_export_dict['Timestamp'],
    source_transaction_note=coinbase_export_dict['Notes'],
    source_transaction_id=coinbase_export_dict['ID'],
    remark="coinbase convert",
    sent=sent,
    sent_net_worth= sent_net_worth,
    sent_wallet_id= wallet_id,
    received= received,
    received_net_worth= received_net_worth,
    received_wallet_id= wallet_id,
    fee= fees,
    fee_net_worth= fees_net_worth,
    fee_wallet_id= fiat_wallet_id
  )
  return transaction


def extract_coinbase_fiat_deposit(coinbase_export_dict, wallet_id, fiat_wallet_id):
  if coinbase_export_dict['Asset'] not in GLOBAL_FIAT_TICKERS:
    raise Exception("Coinbase deposit: non-fiat asset: " + coinbase_export_dict['Asset'])

  sent = FiatAsset("EUR", decimal.Decimal())
  sent_net_worth = sent

  received = parse_prefixed_fiat_str(coinbase_export_dict['Subtotal'])
  received_net_worth = received

  fees = parse_prefixed_fiat_str(coinbase_export_dict['Total (inclusive of fees and/or spread)']) - received_net_worth
  fees_net_worth = fees # mostly 0

  transaction = Transaction(
    id=get_id(),
    type=TransactionType.Transfer,
    UTC_Time=coinbase_export_dict['UTC_Time'],
    source_time_string=coinbase_export_dict['Timestamp'],
    source_transaction_note=coinbase_export_dict['Notes'],
    source_transaction_id=coinbase_export_dict['ID'],
    remark="coinbase fiat deposit",
    sent=sent,
    sent_net_worth= sent_net_worth,
    sent_wallet_id= fiat_wallet_id,
    received= received,
    received_net_worth= received_net_worth,
    received_wallet_id= wallet_id,
    fee= fees,
    fee_net_worth= fees_net_worth,
    fee_wallet_id= fiat_wallet_id
  )
  return transaction


def extract_coinbase_unknown_send(coinbase_export_dict, wallet_id, fiat_wallet_id):
  if coinbase_export_dict['Asset'] in GLOBAL_FIAT_TICKERS:
    raise Exception("Coinbase send: fiat asset: " + coinbase_export_dict['Asset'])

  sent = CryptoAsset(coinbase_export_dict['Asset'],abs(decimal.Decimal(coinbase_export_dict['Quantity Transacted'])), CryptoPlatform.Coinbase)
  # add net worth in case the send is a payment and realizes PNL
  sent_net_worth = parse_prefixed_fiat_str(coinbase_export_dict['Price at Transaction'])
  sent_net_worth.value = sent_net_worth.value * sent.value

  fees = FiatAsset("EUR", decimal.Decimal('0'))
  fees_net_worth = fees

  transaction = Transaction(
    id=get_id(),
    type=TransactionType.UnknownSend,
    UTC_Time=coinbase_export_dict['UTC_Time'],
    source_time_string=coinbase_export_dict['Timestamp'],
    source_transaction_note=coinbase_export_dict['Notes'],
    source_transaction_id=coinbase_export_dict['ID'],
    remark="coinbase send crypto",
    sent=sent,
    sent_net_worth= sent_net_worth,
    sent_wallet_id= wallet_id,
    received= None,
    received_net_worth= None,
    received_wallet_id= "",
    fee= fees,
    fee_net_worth= fees_net_worth,
    fee_wallet_id= fiat_wallet_id
  )
  return transaction


def extract_coinbase_earn_reward(coinbase_export_dict, wallet_id, fiat_wallet_id):
  if "from Coinbase Earn" not in coinbase_export_dict['Notes']:
    raise Exception("Coinbase earn reward: unknown format: " + str(coinbase_export_dict) )
  received = CryptoAsset(coinbase_export_dict['Asset'],decimal.Decimal(coinbase_export_dict['Quantity Transacted']), CryptoPlatform.Coinbase)
  received_net_worth = parse_prefixed_fiat_str(coinbase_export_dict['Price at Transaction'])
  received_net_worth.value = received_net_worth.value * received.value

  fees = FiatAsset("EUR", decimal.Decimal('0'))
  fees_net_worth = fees

  transaction = Transaction(
    id=get_id(),
    type=TransactionType.Reward,
    UTC_Time=coinbase_export_dict['UTC_Time'],
    source_time_string=coinbase_export_dict['Timestamp'],
    source_transaction_note=coinbase_export_dict['Notes'],
    source_transaction_id=coinbase_export_dict['ID'],
    remark="coinbase earn rewards",
    sent=None,
    sent_net_worth= None,
    sent_wallet_id= "",
    received= received,
    received_net_worth= received_net_worth,
    received_wallet_id= wallet_id,
    fee= fees,
    fee_net_worth= fees_net_worth,
    fee_wallet_id= fiat_wallet_id
  )
  return transaction


def extract_coinbase_unknown_receive(coinbase_export_dict, wallet_id, fiat_wallet_id):
  received = CryptoAsset(coinbase_export_dict['Asset'],decimal.Decimal(coinbase_export_dict['Quantity Transacted']), CryptoPlatform.Coinbase)
  received_net_worth = parse_prefixed_fiat_str(coinbase_export_dict['Price at Transaction'])
  received_net_worth.value = received_net_worth.value * received.value

  fees = FiatAsset("EUR", decimal.Decimal('0'))
  fees_net_worth = fees

  transaction = Transaction(
    id=get_id(),
    type=TransactionType.UnknownReceive,
    UTC_Time=coinbase_export_dict['UTC_Time'],
    source_time_string=coinbase_export_dict['Timestamp'],
    source_transaction_note=coinbase_export_dict['Notes'],
    source_transaction_id=coinbase_export_dict['ID'],
    remark="coinbase receive crypto",
    sent=None,
    sent_net_worth= None,
    sent_wallet_id= "",
    received= received,
    received_net_worth= received_net_worth,
    received_wallet_id= wallet_id,
    fee= fees,
    fee_net_worth= fees_net_worth,
    fee_wallet_id= fiat_wallet_id
  )
  return transaction


def extract_coinbase_transfer_to_pro(coinbase_export_dict, wallet_id, fiat_wallet_id, coinbase_pro_wallet_id):
  if "into GDAX" not in coinbase_export_dict['Notes']:
    raise Exception("Coinbase exchange deposit: unknown format: " +str(coinbase_export_dict))
  sent = None
  if coinbase_export_dict['Asset'] in GLOBAL_FIAT_TICKERS:
    sent = FiatAsset(coinbase_export_dict['Asset'],decimal.Decimal(coinbase_export_dict['Quantity Transacted']))
  else:
    sent = CryptoAsset(coinbase_export_dict['Asset'],decimal.Decimal(coinbase_export_dict['Quantity Transacted']), CryptoPlatform.Coinbase)
  # add net worth in case the send is a payment and realizes PNL
  sent_net_worth = parse_prefixed_fiat_str(coinbase_export_dict['Price at Transaction'])
  sent_net_worth.value = sent_net_worth.value * sent.value

  fees = FiatAsset("EUR", decimal.Decimal('0'))
  fees_net_worth = fees

  transaction = Transaction(
    id=get_id(),
    type=TransactionType.Transfer,
    UTC_Time=coinbase_export_dict['UTC_Time'],
    source_time_string=coinbase_export_dict['Timestamp'],
    source_transaction_note=coinbase_export_dict['Notes'],
    source_transaction_id=coinbase_export_dict['ID'],
    remark="coinbase transfer to coinbase pro",
    sent=sent,
    sent_net_worth= sent_net_worth,
    sent_wallet_id= wallet_id,
    received= sent,
    received_net_worth= sent_net_worth,
    received_wallet_id= coinbase_pro_wallet_id,
    fee= fees,
    fee_net_worth= fees_net_worth,
    fee_wallet_id= fiat_wallet_id
  )
  return transaction


def extract_coinbase_transfer_from_pro(coinbase_export_dict, wallet_id, fiat_wallet_id, coinbase_pro_wallet_id):
  sent = None
  if coinbase_export_dict['Asset'] in GLOBAL_FIAT_TICKERS:
    sent = FiatAsset(coinbase_export_dict['Asset'],decimal.Decimal(coinbase_export_dict['Quantity Transacted']))
  else:
    sent = CryptoAsset(coinbase_export_dict['Asset'],decimal.Decimal(coinbase_export_dict['Quantity Transacted']), CryptoPlatform.Coinbase)
  # add net worth in case the send is a payment and realizes PNL
  sent_net_worth = parse_prefixed_fiat_str(coinbase_export_dict['Price at Transaction'])
  sent_net_worth.value = sent_net_worth.value * sent.value

  fees = FiatAsset("EUR", decimal.Decimal('0'))
  fees_net_worth = fees

  transaction = Transaction(
    id=get_id(),
    type=TransactionType.Transfer,
    UTC_Time=coinbase_export_dict['UTC_Time'],
    source_time_string=coinbase_export_dict['Timestamp'],
    source_transaction_note=coinbase_export_dict['Notes'],
    source_transaction_id=coinbase_export_dict['ID'],
    remark="coinbase transfer from coinbase pro",
    sent=sent,
    sent_net_worth= sent_net_worth,
    sent_wallet_id= coinbase_pro_wallet_id,
    received= sent,
    received_net_worth= sent_net_worth,
    received_wallet_id= wallet_id,
    fee= fees,
    fee_net_worth= fees_net_worth,
    fee_wallet_id= fiat_wallet_id
  )
  return transaction


def extract_coinbase_fiat_withdrawal(coinbase_export_dict, wallet_id, fiat_wallet_id):
  if coinbase_export_dict['Asset'] not in GLOBAL_FIAT_TICKERS:
    raise Exception("Coinbase withdrawal: non-fiat asset: " + str(coinbase_export_dict))
  sent = FiatAsset(coinbase_export_dict['Asset'],decimal.Decimal(coinbase_export_dict['Quantity Transacted']))
  sent_net_worth = sent

  received = parse_prefixed_fiat_str(coinbase_export_dict['Total (inclusive of fees and/or spread)'])
  received_net_worth = received

  fees = sent_net_worth - received_net_worth
  fees_net_worth = fees

  transaction = Transaction(
    id=get_id(),
    type=TransactionType.Transfer,
    UTC_Time=coinbase_export_dict['UTC_Time'],
    source_time_string=coinbase_export_dict['Timestamp'],
    source_transaction_note=coinbase_export_dict['Notes'],
    source_transaction_id=coinbase_export_dict['ID'],
    remark="coinbase fiat withdraw",
    sent=sent,
    sent_net_worth= sent_net_worth,
    sent_wallet_id= wallet_id,
    received= sent,
    received_net_worth= sent_net_worth,
    received_wallet_id= fiat_wallet_id,
    fee= fees,
    fee_net_worth= fees_net_worth,
    fee_wallet_id= fiat_wallet_id
  )
  return transaction


def extract_all_from_coinbase_transaction_export(parts, raw_data_csv_name, wallet_id = "coinbase", fiat_wallet_id="fiat", coinbase_pro_wallet_id = "coinbase_pro"):
  with open(raw_data_csv_name, 'r', encoding="utf8") as raw_data_file:
    line = raw_data_file.readline()
    while line.strip() == "" and line is not None:
      line = raw_data_file.readline()
    if line.strip() != "Transactions":
      raise Exception("Unkown coinbase export format: expected 'Transactions', got " + line)
    line = raw_data_file.readline()
    if not line.startswith("User"):
      raise Exception("Unkown coinbase export format: expected 'User.*', got " + line)
    for coinbase_export_dict in csv.DictReader(raw_data_file):
      if len([key for key in COINBASE_TRANSACTION_EXPORT_DICT_KEYS if key not in coinbase_export_dict]) > 0:
        raise Exception("Unknown coinbase export format: "+ json.dumps(coinbase_export_dict))

      if coinbase_export_dict['Price Currency'] not in GLOBAL_FIAT_TICKERS:
        raise Exception("Coinbase buy: unknown price currency: " + coinbase_export_dict['Price Currency'])
      if not coinbase_export_dict['Price at Transaction'].startswith(GLOBAL_FIAT_SYMBOLS[coinbase_export_dict['Price Currency']]):
        raise Exception("Coinbase buy: unknown price format: " + coinbase_export_dict['Price at Transaction'])

      coinbase_export_dict['UTC_Time'] = coinbaseformat_to_tz_aware(coinbase_export_dict['Timestamp'])
      if False:
        pass
      elif coinbase_export_dict['Transaction Type'] == CoinbaseTransactionType.Buy:
        transaction = extract_coinbase_buy_transaction(coinbase_export_dict, wallet_id, fiat_wallet_id)
        parts['buy'].append(transaction)

      elif coinbase_export_dict['Transaction Type'] == CoinbaseTransactionType.Convert:
        transaction = extract_coinbase_convert_transaction(coinbase_export_dict, wallet_id, fiat_wallet_id)
        parts['convert'].append(transaction)

      elif coinbase_export_dict['Transaction Type'] == CoinbaseTransactionType.Deposit:
        transaction = extract_coinbase_fiat_deposit(coinbase_export_dict, wallet_id, fiat_wallet_id)
        parts['deposit'].append(transaction)

      elif coinbase_export_dict['Transaction Type'] == CoinbaseTransactionType.Send:
        transaction = extract_coinbase_unknown_send(coinbase_export_dict, wallet_id, fiat_wallet_id)
        parts['send'].append(transaction)

      elif coinbase_export_dict['Transaction Type'] == CoinbaseTransactionType.Receive:
        if coinbase_export_dict['Asset'] in GLOBAL_FIAT_TICKERS:
          raise Exception("Coinbase receive: fiat asset: " + coinbase_export_dict['Asset'])
        if "from Coinbase Earn" in coinbase_export_dict['Notes']:
          transaction = extract_coinbase_earn_reward(coinbase_export_dict, wallet_id, fiat_wallet_id)
          parts['reward'].append(transaction)
        else:
          transaction = extract_coinbase_unknown_receive(coinbase_export_dict, wallet_id, fiat_wallet_id)
          parts['receive'].append(transaction)

      elif coinbase_export_dict['Transaction Type'] == CoinbaseTransactionType.ExchangeDeposit:
        transaction = extract_coinbase_transfer_to_pro(coinbase_export_dict, wallet_id, fiat_wallet_id, coinbase_pro_wallet_id)
        parts['exchange_deposit'].append(transaction)

      elif coinbase_export_dict['Transaction Type'] in [CoinbaseTransactionType.ExchangeWithdrawal, CoinbaseTransactionType.ProWithdrawal]:
        transaction = extract_coinbase_transfer_from_pro(coinbase_export_dict, wallet_id, fiat_wallet_id, coinbase_pro_wallet_id)
        parts['exchange_withdrawal'].append(transaction)

      elif coinbase_export_dict['Transaction Type'] == CoinbaseTransactionType.Withdrawal:
        transaction = extract_coinbase_fiat_withdrawal(coinbase_export_dict, wallet_id, fiat_wallet_id)
        parts['withdrawal'].append(transaction)

      else:
        raise Exception("Coinbase transaction type not implemented: " + str(coinbase_export_dict))
  return parts



