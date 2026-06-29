import csv
import dataclasses
import datetime
import itertools
import re
import decimal
import enum
import typing
import json
import uuid
import math
from collections import deque

decimal.getcontext().prec = 100

GLOBAL_FIAT_TICKERS = {
  "EUR",
  "USD"
}
GLOBAL_FIAT_SYMBOLS = {
  "EUR": "€",
  "USD": "$"
}
GLOBAL_FIAT_BY_SYMBOL = {
  "€": "EUR",
  "$": "USD"
}

class TransactionType:
  UnknownSend = "unknown_send" # crypto send and don't know receiver / payment / transfer to be resolved
  UnknownReceive = "unknown_receive" # crypto receive and don't know sender / payment / transfer to be resolved
  Transfer = "transfer" # from wallet, to wallet, sent + received + fee, may not have a fee
  Buy = "buy" # all fiat -> crypto, send + receive + fee. may not have a fee
  Sell = "sell" # all crypto -> fiat, send + receive + fee. may not have a fee
  Trade = "trade" # trade from asset to another, send + receive + fee. may not have a fee. ICO goes also into this
  Airdrop = "airdrop"
  Reward = "reward" # staking rewards, simple earn, contest rewards, referral bonus, card cashback
  RewardReversal = "reward_reversal" # cashback reversal, e.g. when payment was cancelled
  Rebate = "rebate" # ONLY CRYPTO, rebate from card use or accrued fee from referred friends
  GiftSend = "gift_send"
  GiftReceive = "gift_receive"
  FuturesFee = "futures_fee" # nonreducible from tax
  FuturesRealizedLoss = "futures_realized_loss" # nonreducible from tax
  FuturesRealizedProfit = "futures_realized_profit"
  FuturesOtherProfit = "futures_other_profit"
  MintNFT = "mint_nft" # fee + received
  HardFork = "fork"
  Rebrand = "token_rebrand" # switch of an asset from old to new
  ServiceBuy = "service_buy" # buy services with crypto, realizes profit or loss for the amount
  ApproveContract = "approve_contract" # buy services/similar? realizes profit or loss for the amount
  ChainActionFee = "chain_action_fee" # buy services/similar? realizes profit or loss for the fee amount

class CryptoPlatform:
  Coinbase = "Coinbase"
  CoinbasePro = "CoinbasePro"
  Binance = "Binance"
  CryptoCom = "CryptoCom"
  BinanceSmartChain = "BinanceSmartChain"
  CronosChainOld = "CronosChain_old"
  Ethereum = "Ethereum"
  TerraClassic = "TerraClassic"

class AssetType:
  Fiat = "Fiat"
  Crypto = "Crypto"
  NFT = "NFT"

FIAT_DECIMALS = decimal.Decimal(8)
FIAT_DECIMAL_CORRECTION_MULTIPLIER = pow(decimal.Decimal(10), FIAT_DECIMALS)

CRYPTO_DECIMALS = decimal.Decimal(24)
CRYPTO_DECIMAL_CORRECTION_MULTIPLIER = pow(decimal.Decimal(10), CRYPTO_DECIMALS)

class Asset:
  @property
  def type(self):
    return ""
  
  def get_simple_key(self) -> str:
    "Key for recognition over platforms"
    raise Exception("Not implemented")

  def get_complex_key(self) -> str:
    "Key for recognition on a single platform"
    raise Exception("Not implemented")

  def to_json_obj(self) -> dict:
    raise Exception("Not implemented")
  
  @staticmethod
  def from_json_obj(obj):
    if obj is None:
      return None
    if obj['type'] == AssetType.Fiat:
      return FiatAsset.from_json_obj(obj)
    if obj['type'] == AssetType.Crypto:
      return CryptoAsset.from_json_obj(obj)
    if obj['type'] == AssetType.NFT:
      return NFTAsset.from_json_obj(obj)
    raise Exception(f"Unknown asset type: {obj['type']}")

@dataclasses.dataclass
class FiatAsset(Asset):
  coin: str
  value: decimal.Decimal

  @property
  def type(self):
    return AssetType.Fiat

  @staticmethod
  def from_approximate_value(coin: str, value: decimal.Decimal):
    "Rounds the value to FIAT_DECIMALS digits"
    value_rounded = round(value, int(FIAT_DECIMALS))
    return FiatAsset(coin, value_rounded)

  def as_approximate(self):
    "Rounds the value to FIAT_DECIMALS digits"
    return FiatAsset.from_approximate_value(self.coin, self.value)

  def to_report_str(self):
    return f"{str(self.value)} {GLOBAL_FIAT_SYMBOLS[self.coin]}"

  @staticmethod
  def from_json_obj(obj):
    if obj['coin'] not in GLOBAL_FIAT_TICKERS:
      raise Exception(f"Unknown fiat ticker: {obj['coin']}")
    return FiatAsset(
      coin=obj['coin'],
      value=decimal.Decimal(obj['value']),
    )
  
  def to_json_obj(self):
    return {
      "type": self.type,
      "coin": self.coin,
      "value": str(self.value),
    }
  
  def validate_math(self, other):
    if self.type != other.type:
      raise Exception("Not the same type: " + self.type + " != " + other.type)
    if self.coin != other.coin:
      raise Exception("Not the same asset: " + self.coin + " != " + other.coin)

  def __lt__(self, other):
    self.validate_math(other)
    return self.value < other.value

  def __neg__(self):
    return FiatAsset(self.coin, -self.value)

  def __add__(self, other):
    self.validate_math(other)
    return FiatAsset(self.coin, self.value + other.value)

  def __sub__(self, other):
    self.validate_math(other)
    return FiatAsset(self.coin, self.value - other.value)

  def __abs__(self):
    return FiatAsset(self.coin, abs(self.value))

  def __truediv__(self, other):
    if isinstance(other, decimal.Decimal):
      return FiatAsset(self.coin, self.value / other)
    raise Exception("FiatAsset div with asset")
  
  def __mul__(self, other):
    if isinstance(other, decimal.Decimal):
      return FiatAsset(self.coin, self.value * other)
    raise Exception("FiatAsset multiply with asset")
  
  def split_into_amounts(self, count: int):
    "Divide that preserves total amount"
    if count == 1:
      return [FiatAsset(self.coin, self.value)]
    part = (math.floor(self.value / decimal.Decimal(count) * FIAT_DECIMAL_CORRECTION_MULTIPLIER) / FIAT_DECIMAL_CORRECTION_MULTIPLIER)
    correction = self.value - part * decimal.Decimal(count)
    amounts = []
    for c in range(count):
      amounts.append(FiatAsset(self.coin, part))
    amounts[-1].value += correction
    return amounts

  def split_by_amounts(self, amounts: list[decimal.Decimal]):
    "Split that preserves total amount"
    if len(amounts) == 0:
      raise Exception(f"Missing amounts: {self}")
    if len(amounts) == 1:
      return [FiatAsset(self.coin, self.value)]
    total = sum(amounts, decimal.Decimal(0))
    amount_left = FiatAsset(self.coin, self.value)
    parts = []
    for amount in amounts:
      part, amount_left = amount_left.split_by_percent(amount / total)
      parts.append(part)
    if amount_left.value != decimal.Decimal(0):
      parts[-1].value += amount_left.value
    return parts

  def split_by_percent(self, percent: decimal.Decimal):
    "Split that preserves total amount"
    if percent == decimal.Decimal(1):
      return FiatAsset(self.coin, self.value), FiatAsset(self.coin, decimal.Decimal(0))
    taken_part = math.floor(percent * self.value * FIAT_DECIMAL_CORRECTION_MULTIPLIER) / FIAT_DECIMAL_CORRECTION_MULTIPLIER
    amount_left = self.value - taken_part
    return FiatAsset(self.coin, taken_part), FiatAsset(self.coin, amount_left)

  def get_simple_key(self):
    "Key for recognition over platforms"
    return self.coin.upper()

  def get_complex_key(self):
    "Key for recognition on a single platform"
    return f"FIAT({self.coin.upper()})"


@dataclasses.dataclass
class CryptoAsset(Asset):
  coin: str
  value: decimal.Decimal
  platform: str = ""
  contract_address: str = ""

  @property
  def type(self):
    return AssetType.Crypto
  
  @staticmethod
  def from_json_obj(obj):
    return CryptoAsset(
      coin=obj['coin'],
      value=decimal.Decimal(obj['value']),
      platform=obj['platform'],
      contract_address=obj['contract_address'],
    )
  
  def to_json_obj(self):
    return {
      "type": self.type,
      "coin": self.coin,
      "value": str(self.value),
      "platform": self.platform,
      "contract_address": self.contract_address,
    }

  def validate_math(self, other):
    if self.type != other.type:
      raise Exception("Not the same type: " + self.type + " != " + other.type)
    if self.coin.upper() != other.coin.upper():
      raise Exception("Not the same asset: " + self.coin + " != " + other.coin)
    if self.platform != other.platform:
      raise Exception("Not the same platform: " + self.platform + " != " + other.platform)
    if self.contract_address != other.contract_address:
      raise Exception("Not the same contract address: " + self.contract_address + " != " + other.contract_address)

  def __add__(self, other):
    self.validate_math(other)
    return CryptoAsset(self.coin, self.value + other.value, self.platform, self.contract_address)

  def __sub__(self, other):
    self.validate_math(other)
    return CryptoAsset(self.coin, self.value - other.value, self.platform,  self.contract_address)
  
  def __abs__(self):
    return CryptoAsset(self.coin, abs(self.value), self.platform, self.contract_address)
  
  def __truediv__(self, other):
    if isinstance(other, decimal.Decimal):
      return CryptoAsset(self.coin, self.value / other, self.platform, self.contract_address)
    raise Exception("CryptoAsset div with asset")

  def get_simple_key(self):
    "Key for recognition over platforms"
    return self.coin.upper()

  def get_complex_key(self):
    "Key for recognition on a single platform"
    return f"CRYPTO({self.coin.upper()},{self.platform},{self.contract_address})"  
  
  def split_into_amounts(self, count: int):
    "Divide that preserves total amount"
    if count == 1:
      return [CryptoAsset(self.coin, self.value, self.platform, self.contract_address)]
    part = (math.floor(self.value / decimal.Decimal(count) * CRYPTO_DECIMAL_CORRECTION_MULTIPLIER) / CRYPTO_DECIMAL_CORRECTION_MULTIPLIER)
    correction = self.value - part * decimal.Decimal(count)
    amounts = []
    for c in range(count):
      amounts.append(CryptoAsset(self.coin, part, self.platform, self.contract_address))
    amounts[-1].value += correction
    return amounts


@dataclasses.dataclass
class NFTAsset(Asset):
  chain: str
  contract_address: str
  collection_name: str
  collection_symbol: str
  nft_id: str
  quantity: str

  @property
  def type(self):
    return AssetType.NFT

  @property
  def platform(self):
    return self.chain
  
  @staticmethod
  def from_json_obj(obj):
    return NFTAsset(
      chain=obj['chain'],
      contract_address=obj['contract_address'],
      collection_name=obj['collection_name'],
      collection_symbol=obj['collection_symbol'],
      nft_id=obj['nft_id'],
      quantity=obj['quantity'],
    )
  
  def to_json_obj(self):
    return {
      "type": self.type,
      "chain": self.chain,
      "contract_address": self.contract_address,
      "collection_name": self.collection_name,
      "collection_symbol": self.collection_symbol,
      "nft_id": self.nft_id,
      "quantity": self.quantity,
    }

  def get_simple_key(self):
    "Key for recognition over platforms"
    return f"{self.collection_symbol}#{self.nft_id}"

  def get_complex_key(self):
    "Key for recognition on a single platform"
    return f"NFT({self.chain},{self.contract_address},{self.collection_name},{self.nft_id},{self.quantity})"

def get_id():
  return str(uuid.uuid4())

@dataclasses.dataclass(kw_only=True)
class Transaction:
  id: str
  type: TransactionType
  UTC_Time: datetime.datetime
  source_time_string: str
  source_transaction_note: str
  source_transaction_id: str # if included in source
  remark: str # where this was created, for example "binance deposit buy"
  sent: None | Asset = None
  sent_net_worth: None | FiatAsset = None
  sent_wallet_id: str = ""
  received: None | Asset = None
  received_net_worth: None | FiatAsset = None
  received_wallet_id: str = ""
  fee: Asset = dataclasses.field(default_factory=lambda: FiatAsset("EUR", decimal.Decimal()))
  fee_net_worth: FiatAsset = dataclasses.field(default_factory=lambda: FiatAsset("EUR", decimal.Decimal()))
  fee_wallet_id: str = ""
  fee_included_in_sent: bool = False
  fee_included_in_received: bool = False

  def to_json_obj(self):
    return {
      "id": self.id,
      "type": self.type,
      "UTC_Time": self.UTC_Time.isoformat(),
      "source_time_string": self.source_time_string,
      "source_transaction_note": self.source_transaction_note,
      "source_transaction_id": self.source_transaction_id,
      "remark": self.remark,
      "sent": None if self.sent is None else self.sent.to_json_obj(),
      "sent_net_worth": None if self.sent_net_worth is None else self.sent_net_worth.to_json_obj(),
      "sent_wallet_id": self.sent_wallet_id,
      "received": None if self.received is None else self.received.to_json_obj(),
      "received_net_worth": None if self.received_net_worth is None else self.received_net_worth.to_json_obj(),
      "received_wallet_id": self.received_wallet_id,
      "fee": None if self.fee is None else self.fee.to_json_obj(),
      "fee_net_worth": None if self.fee_net_worth is None else self.fee_net_worth.to_json_obj(),
      "fee_wallet_id": self.fee_wallet_id,
      "fee_included_in_sent": self.fee_included_in_sent,
      "fee_included_in_received": self.fee_included_in_received,
    }

  @staticmethod
  def from_json_obj(obj):
    id = obj['id']
    if id is None:
      # for manual additions that come from json file
      id = get_id()
    return Transaction(
      id=id,
      type=obj['type'],
      UTC_Time=datetime.datetime.fromisoformat(obj['UTC_Time']),
      source_time_string=obj['source_time_string'],
      source_transaction_note=obj['source_transaction_note'],
      source_transaction_id=obj['source_transaction_id'],
      remark=obj['remark'],
      sent=Asset.from_json_obj(obj['sent']),
      sent_net_worth=Asset.from_json_obj(obj['sent_net_worth']),
      sent_wallet_id=obj['sent_wallet_id'],
      received=Asset.from_json_obj(obj['received']),
      received_net_worth=Asset.from_json_obj(obj['received_net_worth']),
      received_wallet_id=obj['received_wallet_id'],
      fee=Asset.from_json_obj(obj['fee']),
      fee_net_worth=Asset.from_json_obj(obj['fee_net_worth']),
      fee_wallet_id=obj['fee_wallet_id'],
      fee_included_in_sent=obj['fee_included_in_sent'],
      fee_included_in_received=obj['fee_included_in_received'],
    )

BINANCE_CRYPTO_COM_TICKER_TRANSLATIONS = {
  "IOTA": "MIOTA"
}
CRYPTO_COM_UNRECOGNIZED_ASSETS = {
  "BEAMX"
}

def collect_balances_by_wallet(transactions: list[Transaction], wallets = {}):
  special_token_to_take_into_account = ""
  for tr in transactions:
    printed = False
    if tr.fee_wallet_id != "":
      wallet = wallets.setdefault(tr.fee_wallet_id, {})
      if tr.fee is not None:
        if tr.fee.type in [AssetType.Fiat, AssetType.Crypto]:
          if tr.fee.coin == special_token_to_take_into_account:
            printed =True
            print("fee",tr.fee.value, tr.remark)
          if tr.fee.type == AssetType.Crypto:
            key = tr.fee.coin + " (" + tr.fee.contract_address + ")"
            value = wallet.setdefault(key, decimal.Decimal('0'))
            wallet[key] = value - tr.fee.value
          else:
            value = wallet.setdefault(tr.fee.coin, decimal.Decimal('0'))
            wallet[tr.fee.coin] = value - tr.fee.value
        else:
          raise Exception("not implemented")
    if tr.sent_wallet_id != "":
      wallet = wallets.setdefault(tr.sent_wallet_id, {})
      if tr.sent is not None:
        if tr.sent.type in [AssetType.Fiat, AssetType.Crypto]:
          if tr.sent.coin == special_token_to_take_into_account and not printed:
            printed =True
            print("send", tr.sent.value, tr.remark)
          elif  tr.sent.coin == special_token_to_take_into_account and printed:
            raise Exception()
          if tr.sent.type == AssetType.Crypto:
            key = tr.sent.coin + " (" + tr.sent.contract_address + ")"
            value = wallet.setdefault(key, decimal.Decimal('0'))
            wallet[key] = value - tr.sent.value
          else:
            value = wallet.setdefault(tr.sent.coin, decimal.Decimal('0'))
            wallet[tr.sent.coin] = value - tr.sent.value
        elif tr.sent.type == AssetType.NFT:
          key = tr.sent.get_complex_key()
          value = wallet.setdefault(key, decimal.Decimal('0'))
          wallet[key] = value - decimal.Decimal('1')
        else:
          raise Exception("not implemented")
    if tr.received_wallet_id != "":
      wallet = wallets.setdefault(tr.received_wallet_id, {})
      if tr.received is not None:
        if tr.received.type in [AssetType.Fiat, AssetType.Crypto]:          
          if tr.received.coin == special_token_to_take_into_account and not printed:
            print("receive",tr.received.value,tr.remark)
          elif  tr.received.coin == special_token_to_take_into_account and printed:
            raise Exception()
          if tr.received.type == AssetType.Crypto:
            key = tr.received.coin + " (" + tr.received.contract_address + ")"
            value = wallet.setdefault(key, decimal.Decimal('0'))
            wallet[key] = value + tr.received.value
          else:
            value = wallet.setdefault(tr.received.coin, decimal.Decimal('0'))
            wallet[tr.received.coin] = value + tr.received.value
        elif tr.received.type == AssetType.NFT:
          key = tr.received.get_complex_key()
          value = wallet.setdefault(key, decimal.Decimal('0'))
          wallet[key] = value + decimal.Decimal('1')
        else:
          print(tr)
          raise Exception("not implemented")
  return wallets

def print_balances_by_wallet(wallets = {}, hide_nft = False):
  for wallet_id, balance in wallets.items():
    print()
    print(f"Wallet '{wallet_id}':")
    for coin, value in balance.items():
      if coin.startswith("NFT") and hide_nft:
        continue
      print(f"  {coin}: {value}")
    print()


def match_unknown_sends_and_receives(time_sorted_transactions, transfer_timedelta_slip=datetime.timedelta(minutes=60)):
  rest_transactions = []
  unknown_sends = []
  unknown_receives = []
  for tr in time_sorted_transactions:
    if tr.type == TransactionType.UnknownSend:
      unknown_sends.append(tr)
    elif tr.type == TransactionType.UnknownReceive:
      unknown_receives.append(tr)
    else:
      rest_transactions.append(tr)

  transactions = []
  matched_transfers = [] # [[matched,send,receive], ...] for checking if the matches are correct
  unknown_after_match = []
  rest_i = 0
  send_i = 0
  receive_i = 0
  while send_i < len(unknown_sends) and receive_i < len(unknown_receives):
    send = unknown_sends[send_i]
    receive = unknown_receives[receive_i]
    if rest_i < len(rest_transactions):
      other = rest_transactions[rest_i]
      if other.UTC_Time < send.UTC_Time and other.UTC_Time < receive.UTC_Time:
        transactions.append(other)
        rest_i += 1
        continue
    if send.sent_wallet_id == receive.received_wallet_id:
      if send.UTC_Time < receive.UTC_Time:
        send_i += 1
        transactions.append(send)
        unknown_after_match.append(send)
      else:
        receive_i += 1
        transactions.append(receive)
        unknown_after_match.append(receive)
      continue
    # if receive.UTC_Time < send.UTC_Time:
    #   receive_i += 1
    #   transactions.append(receive)
    #   unknown_after_match.append(receive)
    #   continue

    # receive may come before send, since binance sees transfer on network to be done
    # after some number of confirmations, and other exchanges might accept less confirmations
    # -> receive on other end happens before binance registers send time
    if send.sent.type == receive.received.type and abs(receive.UTC_Time - send.UTC_Time) < transfer_timedelta_slip:
      if send.sent.type == AssetType.Fiat:
        raise Exception("Unknown send FIAT: " + str(send))
      elif send.sent.type == AssetType.NFT:
        if send.sent.get_complex_key() != receive.received.get_complex_key():
          if send.UTC_Time < receive.UTC_Time:
            send_i += 1
            transactions.append(send)
            unknown_after_match.append(send)
          else:
            receive_i += 1
            transactions.append(receive)
            unknown_after_match.append(receive)
          continue
        fee = None
        fee_worth = None
        fee_wallet = ""
        if send.fee_wallet_id != "" and send.fee is not None and send.fee.value != decimal.Decimal('0'):
          fee = send.fee
          fee_worth = send.fee_net_worth
          fee_wallet = send.fee_wallet_id
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.Transfer,
          UTC_Time=min(send.UTC_Time, receive.UTC_Time),
          source_time_string=send.source_time_string,
          source_transaction_id=send.source_transaction_id,
          source_transaction_note=" ".join([send.source_transaction_note, receive.source_transaction_note]).strip(),
          remark=" ".join(["Matched transfer:", send.remark, receive.remark]).strip(),
          sent=send.sent,
          sent_net_worth=send.sent_net_worth,
          sent_wallet_id=send.sent_wallet_id,
          received=receive.received,
          received_net_worth=receive.received_net_worth,
          received_wallet_id=receive.received_wallet_id,
          fee=fee,
          fee_net_worth=fee_worth,
          fee_wallet_id=fee_wallet
        )
        transactions.append(transaction)
        matched_transfers.append([transaction, send, receive])
        send_i += 1
        receive_i += 1
        continue
      elif send.sent.type == AssetType.Crypto:
        if send.sent.coin.upper() != receive.received.coin.upper():
          if send.UTC_Time < receive.UTC_Time:
            send_i += 1
            transactions.append(send)
            unknown_after_match.append(send)
          else:
            receive_i += 1
            transactions.append(receive)
            unknown_after_match.append(receive)
          continue
        fee = FiatAsset("EUR", decimal.Decimal(0))
        fee_worth = FiatAsset("EUR", decimal.Decimal(0))
        fee_wallet = ""
        if send.fee_wallet_id != "" and send.fee is not None and send.fee.value != decimal.Decimal('0'):
          fee = send.fee
          fee_worth = send.fee_net_worth
          fee_wallet = send.fee_wallet_id
        transaction = Transaction(
          id=get_id(),
          type= TransactionType.Transfer,
          UTC_Time=min(send.UTC_Time, receive.UTC_Time),
          source_time_string=send.source_time_string,
          source_transaction_id=send.source_transaction_id,
          source_transaction_note=" ".join([send.source_transaction_note, receive.source_transaction_note]).strip(),
          remark=" ".join(["Matched transfer:", send.remark, receive.remark]).strip(),
          sent=send.sent,
          sent_net_worth=send.sent_net_worth,
          sent_wallet_id=send.sent_wallet_id,
          received=receive.received,
          received_net_worth=receive.received_net_worth,
          received_wallet_id=receive.received_wallet_id,
          fee=fee,
          fee_net_worth=fee_worth,
          fee_wallet_id=fee_wallet,
        )
        transactions.append(transaction)
        matched_transfers.append([transaction, send, receive])
        send_i += 1
        receive_i += 1
        continue
      else:
        raise NotImplementedError()
    if send.UTC_Time < receive.UTC_Time:
      send_i += 1
      transactions.append(send)
      unknown_after_match.append(send)
    else:
      receive_i += 1
      transactions.append(receive)
      unknown_after_match.append(receive)
  while rest_i < len(rest_transactions) or send_i < len(unknown_sends) or receive_i < len(unknown_receives):
    if send_i < len(unknown_sends):
      send = unknown_sends[send_i]
      send_i += 1
      unknown_after_match.append(send)
      if rest_i < len(rest_transactions):
        other = rest_transactions[rest_i]
        rest_i += 1
        if other.UTC_Time < send.UTC_Time:
          transactions.append(other)
          transactions.append(send)
        else:
          transactions.append(send)
          transactions.append(other)
      else:
        transactions.append(send)
    elif receive_i < len(unknown_receives):
      receive = unknown_sends[receive_i]
      receive_i += 1
      unknown_after_match.append(receive)
      if rest_i < len(rest_transactions):
        other = rest_transactions[rest_i]
        rest_i += 1
        if other.UTC_Time < receive.UTC_Time:
          transactions.append(other)
          transactions.append(receive)
        else:
          transactions.append(receive)
          transactions.append(other)
      else:
        transactions.append(receive)
    else:
      transactions.append(rest_transactions[rest_i])
      rest_i += 1
  return transactions, matched_transfers, unknown_after_match


if __name__ == "__main__":
  f = FiatAsset("EUR", decimal.Decimal(1))
  print(f.split_into_amounts(3))