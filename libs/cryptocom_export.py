import csv
import decimal
import typing
import json

from libs.binance_price_history import get_EUR_price_for_asset
from libs.generic_transactions import GLOBAL_FIAT_TICKERS, CryptoAsset, CryptoPlatform, FiatAsset, Transaction, TransactionType, get_id
from libs.utils import isoformat_to_tz_aware


class CryptoComTransactionType:
  CryptoBuyWithFiat = 'viban_purchase'
  CryptoSellToFiat = 'crypto_viban_exchange'
  CryptoExchange = 'crypto_exchange' # crypto trade
  CryptoPurchase = 'crypto_purchase'
  ReferralGift = 'referral_gift'
  ReferralBonus = 'referral_bonus'
  Reimbursement = 'reimbursement' # e.g. 'Card Rebate: Spotify' payment due to card benefits
  ReferralCardCashback = "referral_card_cashback" # cashback on card payments
  CardCashbackReverted = "card_cashback_reverted" # when a card payment has been cancelled
  AdminWalletCredited = 'admin_wallet_credited' # hard forks and other adjustments, e.g. add ETHW as airdrop
  CryptoDeposit = 'crypto_deposit' # deposit crypto from network
  CryptoWithdrawal = 'crypto_withdrawal' # withdraw crypto to network
  # Ignoring lockups, since they are n amount in, n amount back. 
  # These could be taken into account in lot-based FIFO.
  LockupLock = 'lockup_lock' # when some amount of currency is locked for stake etc
  LockupUnlock = 'lockup_unlock' # when some amount of currency is unlocked from stake etc


CRYPTO_COM_TRANSACTION_EXPORT_DICT_KEYS = [
  "Timestamp (UTC)", # in format '2022-11-13 10:09:27'
  "Transaction Description", # a remark, e.g. 'Withdraw ETH (ERC20)' 'EUR -> ETH' 'CRO Unlock'
  "Currency", # 'CRO'
  "Amount", # '-1221.12345678'
  "To Currency", # 'ETH'
  "To Amount", # '0.06292'
  "Native Currency", # 'EUR'
  "Native Amount", # '73.12345678901234567890123456789012'
  "Native Amount (in USD)", # '77.12345678901234567890123456789123456789234'
  "Transaction Kind", # 'crypto_exchange'
  "Transaction Hash" # on crypto_withdrawal and crypto_deposit '0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef'
]
# extended with UTC_Time


def extract_all_from_crypto_com_crypto_transaction_export(raw_data_csv_name, crypto_com_wallet_id="crypto_com", fiat_wallet_id="fiat_wallet"):
  transactions = []
  has_admin_credited_transactions = False
  has_lockups = False
  with open(raw_data_csv_name, 'r', encoding="utf8") as raw_data_file:
    for cryptocom_dict in csv.DictReader(raw_data_file):
      if len([key for key in CRYPTO_COM_TRANSACTION_EXPORT_DICT_KEYS if key not in cryptocom_dict]) > 0:
        raise Exception("Unknown cryptocom export format: "+ json.dumps(cryptocom_dict))
      cryptocom_dict['UTC_Time'] = isoformat_to_tz_aware(cryptocom_dict['Timestamp (UTC)'])

      net_worth = FiatAsset("EUR", decimal.Decimal('0'))
      if cryptocom_dict['Native Currency'] == "EUR":
        net_worth = FiatAsset(cryptocom_dict['Native Currency'], abs(decimal.Decimal(cryptocom_dict['Native Amount'])))
      else:
        net_worth = get_EUR_price_for_asset(cryptocom_dict['UTC_Time'], FiatAsset("USD", abs(decimal.Decimal(cryptocom_dict['Native Amount (in USD)']))))

      ticker = cryptocom_dict['Currency']
      amount = decimal.Decimal(cryptocom_dict['Amount'])
      remark = cryptocom_dict['Transaction Description']

      if cryptocom_dict['Transaction Kind'] == CryptoComTransactionType.CryptoBuyWithFiat:
        if ticker not in GLOBAL_FIAT_TICKERS:
          raise Exception("Cryptocom transaction export: unknown fiat ticker: " + str(cryptocom_dict))
        to_ticker = cryptocom_dict['To Currency']
        to_amount = abs(decimal.Decimal(cryptocom_dict['To Amount']))
        if to_ticker in GLOBAL_FIAT_TICKERS:
          raise Exception("Cryptocom trade fiat -> fiat: " + str(cryptocom_dict))

        sent = abs(FiatAsset(ticker, amount))
        sent_net_worth = net_worth
        received = CryptoAsset(to_ticker, to_amount, CryptoPlatform.CryptoCom)
        received_net_worth = net_worth
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.Buy,
          UTC_Time=cryptocom_dict['UTC_Time'],
          source_time_string=cryptocom_dict['Timestamp (UTC)'],
          source_transaction_id="",
          source_transaction_note=remark,
          remark="Crypto com fiat to crypto",
          sent=sent,
          sent_net_worth=sent_net_worth,
          sent_wallet_id=fiat_wallet_id,
          received=received,
          received_net_worth=received_net_worth,
          received_wallet_id=crypto_com_wallet_id,
        )
        transactions.append(transaction)

      elif cryptocom_dict['Transaction Kind'] == CryptoComTransactionType.CryptoSellToFiat:
        if ticker in GLOBAL_FIAT_TICKERS:
          raise Exception("Cryptocom trade fiat -> fiat: " + str(cryptocom_dict))
        to_ticker = cryptocom_dict['To Currency']
        to_amount = abs(decimal.Decimal(cryptocom_dict['To Amount']))
        if to_ticker not in GLOBAL_FIAT_TICKERS:
          raise Exception("Cryptocom transaction export: unknown fiat ticker: " + str(cryptocom_dict))

        sent = abs(CryptoAsset(ticker, amount, CryptoPlatform.CryptoCom))
        sent_net_worth = net_worth
        received = abs(FiatAsset(to_ticker, to_amount))
        received_net_worth = net_worth
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.Sell,
          UTC_Time=cryptocom_dict['UTC_Time'],
          source_time_string=cryptocom_dict['Timestamp (UTC)'],
          source_transaction_id="",
          source_transaction_note=remark,
          remark="Crypto com crypto to fiat",
          sent=sent,
          sent_net_worth=sent_net_worth,
          sent_wallet_id=crypto_com_wallet_id,
          received=received,
          received_net_worth=received_net_worth,
          received_wallet_id=fiat_wallet_id,
        )
        transactions.append(transaction)

      elif cryptocom_dict['Transaction Kind'] == CryptoComTransactionType.CryptoExchange:
        to_ticker = cryptocom_dict['To Currency']
        to_amount = abs(decimal.Decimal(cryptocom_dict['To Amount']))
        if ticker in GLOBAL_FIAT_TICKERS or to_ticker in GLOBAL_FIAT_TICKERS:
          raise Exception("Cryptocom crypto trade with fiat: " + str(cryptocom_dict))

        sent = CryptoAsset(ticker, abs(amount), CryptoPlatform.CryptoCom)
        sent_net_worth = net_worth
        received = CryptoAsset(to_ticker, abs(to_amount), CryptoPlatform.CryptoCom)
        received_net_worth = net_worth
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.Trade,
          UTC_Time=cryptocom_dict['UTC_Time'],
          source_time_string=cryptocom_dict['Timestamp (UTC)'],
          source_transaction_id="",
          source_transaction_note=remark,
          remark="Crypto com crypto to crypto",
          sent=sent,
          sent_net_worth=sent_net_worth,
          sent_wallet_id=crypto_com_wallet_id,
          received=received,
          received_net_worth=received_net_worth,
          received_wallet_id=crypto_com_wallet_id,
        )
        transactions.append(transaction)

      elif cryptocom_dict['Transaction Kind'] == CryptoComTransactionType.CryptoPurchase:
        if ticker in GLOBAL_FIAT_TICKERS:
          raise Exception("Cryptocom purchase fiat -> fiat: " + str(cryptocom_dict))

        sent = net_worth
        sent_net_worth = net_worth
        received = CryptoAsset(ticker, abs(amount), CryptoPlatform.CryptoCom)
        received_net_worth = net_worth
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.Buy,
          UTC_Time=cryptocom_dict['UTC_Time'],
          source_time_string=cryptocom_dict['Timestamp (UTC)'],
          source_transaction_id="",
          source_transaction_note=remark,
          remark="Crypto com fiat to crypto, crypto purchase",
          sent=sent,
          sent_net_worth=sent_net_worth,
          sent_wallet_id=fiat_wallet_id,
          received=received,
          received_net_worth=received_net_worth,
          received_wallet_id=crypto_com_wallet_id,
        )
        transactions.append(transaction)

      elif cryptocom_dict['Transaction Kind'] in [CryptoComTransactionType.ReferralGift, CryptoComTransactionType.ReferralBonus]:
        received = None
        if ticker in GLOBAL_FIAT_TICKERS:
          received = FiatAsset(ticker, abs(amount))
        else:
          received = CryptoAsset(ticker, abs(amount), CryptoPlatform.CryptoCom)
        received_net_worth = net_worth
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.Reward,
          UTC_Time=cryptocom_dict['UTC_Time'],
          source_time_string=cryptocom_dict['Timestamp (UTC)'],
          source_transaction_id="",
          source_transaction_note=remark,
          remark="Crypto com referral bonus",
          received=received,
          received_net_worth=received_net_worth,
          received_wallet_id=crypto_com_wallet_id,
        )
        transactions.append(transaction)

      elif cryptocom_dict['Transaction Kind'] == CryptoComTransactionType.Reimbursement:
        received = None
        if ticker in GLOBAL_FIAT_TICKERS:
          received = FiatAsset(ticker, abs(amount))
        else:
          received = CryptoAsset(ticker, abs(amount), CryptoPlatform.CryptoCom)
        received_net_worth = net_worth
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.Rebate,
          UTC_Time=cryptocom_dict['UTC_Time'],
          source_time_string=cryptocom_dict['Timestamp (UTC)'],
          source_transaction_id="",
          source_transaction_note=remark,
          remark="Crypto com card reimbursement from services",
          received=received,
          received_net_worth=received_net_worth,
          received_wallet_id=crypto_com_wallet_id,
        )
        transactions.append(transaction)

      elif cryptocom_dict['Transaction Kind'] == CryptoComTransactionType.ReferralCardCashback:
        received = None
        if ticker in GLOBAL_FIAT_TICKERS:
          received = FiatAsset(ticker, abs(amount))
        else:
          received = CryptoAsset(ticker, abs(amount), CryptoPlatform.CryptoCom)
        received_net_worth = net_worth
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.Reward,
          UTC_Time=cryptocom_dict['UTC_Time'],
          source_time_string=cryptocom_dict['Timestamp (UTC)'],
          source_transaction_id="",
          source_transaction_note=remark,
          remark="Crypto com card cashback",
          received=received,
          received_net_worth=received_net_worth,
          received_wallet_id=crypto_com_wallet_id,
        )
        transactions.append(transaction)

      elif cryptocom_dict['Transaction Kind'] == CryptoComTransactionType.CardCashbackReverted:
        sent = None
        if ticker in GLOBAL_FIAT_TICKERS:
          sent = FiatAsset(ticker, abs(amount))
        else:
          sent = CryptoAsset(ticker, abs(amount), CryptoPlatform.CryptoCom)
        sent_net_worth = net_worth
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.RewardReversal,
          UTC_Time=cryptocom_dict['UTC_Time'],
          source_time_string=cryptocom_dict['Timestamp (UTC)'],
          source_transaction_id="",
          source_transaction_note=remark,
          remark="Crypto com card cashback reversal",
          sent=sent,
          sent_net_worth=sent_net_worth,
          sent_wallet_id=crypto_com_wallet_id,
        )
        transactions.append(transaction)

      elif cryptocom_dict['Transaction Kind'] == CryptoComTransactionType.CryptoDeposit:
        if ticker in GLOBAL_FIAT_TICKERS:
          raise Exception("Cryptocom crypto deposit: fiat: " + str(cryptocom_dict))
        received = CryptoAsset(ticker, abs(amount), CryptoPlatform.CryptoCom)
        received_net_worth = net_worth
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.UnknownReceive,
          UTC_Time=cryptocom_dict['UTC_Time'],
          source_time_string=cryptocom_dict['Timestamp (UTC)'],
          source_transaction_id=cryptocom_dict['Transaction Hash'],
          source_transaction_note=remark,
          remark="Crypto com deposit crypto from network",
          received=received,
          received_net_worth=received_net_worth,
          received_wallet_id=crypto_com_wallet_id,
        )
        transactions.append(transaction)

      elif cryptocom_dict['Transaction Kind'] == CryptoComTransactionType.CryptoWithdrawal:
        if ticker in GLOBAL_FIAT_TICKERS:
          raise Exception("Cryptocom crypto withdrawal: fiat: " + str(cryptocom_dict))
        sent = CryptoAsset(ticker, abs(amount), CryptoPlatform.CryptoCom)
        sent_net_worth = net_worth
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.UnknownSend,
          UTC_Time=cryptocom_dict['UTC_Time'],
          source_time_string=cryptocom_dict['Timestamp (UTC)'],
          source_transaction_id=cryptocom_dict['Transaction Hash'],
          source_transaction_note=remark,
          remark="Crypto com withdraw crypto to network",
          sent=sent,
          sent_net_worth=sent_net_worth,
          sent_wallet_id=crypto_com_wallet_id,
        )
        transactions.append(transaction)

      elif cryptocom_dict['Transaction Kind'] == CryptoComTransactionType.AdminWalletCredited:
        has_admin_credited_transactions = True

      elif cryptocom_dict['Transaction Kind'] in [CryptoComTransactionType.LockupLock, CryptoComTransactionType.LockupUnlock]:
        has_lockups = True

      else:
        raise Exception("Cryptocom tranasction export: not implemented type: " + cryptocom_dict['Transaction Kind'] + " " + str(cryptocom_dict))
  if has_admin_credited_transactions:
    print("MANUALLY CRYPTOCOM: ADD admin_wallet_credited TRANSACTIONS")
  if has_lockups:
    print("NOTE CRYPTOCOM: Ignoring lockups, since they are n amount in, n amount back.\n  These could be taken into account in lot-based FIFO.")
  return transactions
