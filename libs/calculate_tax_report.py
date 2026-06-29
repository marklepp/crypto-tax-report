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
import time
import pathlib
import os
from collections import deque
from libs.generic_transactions import (
  Asset,
  CryptoPlatform,
  FiatAsset,
  CryptoAsset,
  AssetType,
  NFTAsset,
  Transaction,
  TransactionType
)
from libs.binance_price_history import PriceHistory, get_EUR_price_for_asset, get_EUR_price_for_coin


def get_batch_id():
  return str(uuid.uuid4())

def get_batch_name(asset: Asset, batch_id: str, asset_batch_counters: dict[str,int], batch_id_to_name: dict[str,str]):
  if batch_id in batch_id_to_name:
    return batch_id_to_name[batch_id]
  key = asset.get_simple_key()
  count = asset_batch_counters.setdefault(key, 0)
  asset_batch_counters[key] = count + 1
  batch_name = f"{key}_{asset_batch_counters[key]}"
  batch_id_to_name[batch_id] = batch_name
  return batch_name

class SourceEventType:
  Buy = "Buy"
  FuturesRealizedProfit = "FuturesRealizedProfit"
  Reward = "Reward"
  Transfer = "Transfer"
  HandlingFee = "HandlingFee"
  Sell = "Sell"

@dataclasses.dataclass(kw_only=True)
class SourceEvent:
  UTC_Time: datetime.datetime
  @property
  def type(self):
    return ""

  def story(self, language="en") -> str:
    raise Exception(f"Not implemented")
  
  def split_by_percent(self, percent: decimal.Decimal) -> typing.Tuple["SourceEvent", "SourceEvent"]:
    raise Exception()

@dataclasses.dataclass(kw_only=True)
class Buy(SourceEvent):
  cost: FiatAsset
  fee: FiatAsset
  platform: CryptoPlatform
  to_wallet: str

  @property
  def type(self):
    return SourceEventType.Buy

  def story(self, language="en"):
    if language == "en":
      return f"{self.UTC_Time.isoformat(sep=' ')} bought on {self.platform} to wallet '{self.to_wallet}'"
    if language == "fi":
      return f"{self.UTC_Time.isoformat(sep=' ')} ostettu alustalla {self.platform} salkkuun/lompakkoon '{self.to_wallet}'"
    raise Exception(f"Not implemented language: '{language}'")

  def split_by_percent(self, percent):
    taken_cost, remaining_cost = self.cost.split_by_percent(percent)
    taken_fee, remaining_fee = self.fee.split_by_percent(percent)
    return (
      Buy(UTC_Time=self.UTC_Time, cost=taken_cost, fee=taken_fee, platform=self.platform, to_wallet=self.to_wallet),
      Buy(UTC_Time=self.UTC_Time, cost=remaining_cost, fee=remaining_fee, platform=self.platform, to_wallet=self.to_wallet),
    )

@dataclasses.dataclass(kw_only=True)
class Reward(SourceEvent):
  net_worth: FiatAsset
  platform: CryptoPlatform
  to_wallet: str

  @property
  def type(self):
    return SourceEventType.Reward

  def story(self, language="en"):
    if language == "en":
      return f"{self.UTC_Time.isoformat(sep=' ')} received rewards on {self.platform} to wallet '{self.to_wallet}'"
    if language == "fi":
      return f"{self.UTC_Time.isoformat(sep=' ')} palkkio alustalla {self.platform} salkkuun/lompakkoon '{self.to_wallet}'"
    raise Exception(f"Not implemented language: '{language}'")

  def split_by_percent(self, percent):
    taken_net_worth, remaining_net_worth = self.net_worth.split_by_percent(percent)
    return (
      Reward(UTC_Time=self.UTC_Time, net_worth=taken_net_worth, platform=self.platform, to_wallet=self.to_wallet),
      Reward(UTC_Time=self.UTC_Time, net_worth=remaining_net_worth, platform=self.platform, to_wallet=self.to_wallet),
    )

@dataclasses.dataclass(kw_only=True)
class FuturesRealizedProfit(SourceEvent):
  net_worth: FiatAsset
  platform: CryptoPlatform
  to_wallet: str

  @property
  def type(self):
    return SourceEventType.FuturesRealizedProfit

  def story(self, language="en"):
    if language == "en":
      return f"{self.UTC_Time.isoformat(sep=' ')} realized futures profit on {self.platform} to wallet '{self.to_wallet}'"
    if language == "fi":
      return f"{self.UTC_Time.isoformat(sep=' ')} realisoitu voitto futuureista alustalla {self.platform} salkkuun/lompakkoon '{self.to_wallet}'"
    raise Exception(f"Not implemented language: '{language}'")

  def split_by_percent(self, percent):
    taken_net_worth, remaining_net_worth = self.net_worth.split_by_percent(percent)
    return (
      FuturesRealizedProfit(UTC_Time=self.UTC_Time, net_worth=taken_net_worth, platform=self.platform, to_wallet=self.to_wallet),
      FuturesRealizedProfit(UTC_Time=self.UTC_Time, net_worth=remaining_net_worth, platform=self.platform, to_wallet=self.to_wallet),
    )

@dataclasses.dataclass(kw_only=True)
class Sell(SourceEvent):
  revenue: FiatAsset
  fee: FiatAsset
  platform: CryptoPlatform
  from_wallet: str

  @property
  def type(self):
    return SourceEventType.Sell
  
  def story(self, language="en"):
    if language == "en":
      return f"{self.UTC_Time.isoformat(sep=' ')} sold/realized from wallet '{self.from_wallet}'"
    if language == "fi":
      return f"{self.UTC_Time.isoformat(sep=' ')} myyty/realisoitu salkusta/lompakosta '{self.from_wallet}'"
    raise Exception(f"Not implemented language: '{language}'")
  
  def split_by_percent(self, percent):
    taken_rev, remaining_rev = self.revenue.split_by_percent(percent)
    taken_fee, remaining_fee = self.fee.split_by_percent(percent)
    return (
      Sell(UTC_Time=self.UTC_Time, revenue=taken_rev, fee=taken_fee, platform=self.platform, from_wallet=self.from_wallet),
      Sell(UTC_Time=self.UTC_Time, revenue=remaining_rev, fee=remaining_fee, platform=self.platform, from_wallet=self.from_wallet),
    )

@dataclasses.dataclass(kw_only=True)
class HandlingFee(SourceEvent):
  description: str
  fee: FiatAsset

  @property
  def type(self):
    return SourceEventType.HandlingFee

  def story(self, language="en"):
    raise Exception(f"Not implemented language: '{language}'")

  def split_by_percent(self, percent):
    taken_fee, remaining_fee = self.fee.split_by_percent(percent)
    return (
      HandlingFee(UTC_Time=self.UTC_Time, description=self.description, fee=taken_fee),
      HandlingFee(UTC_Time=self.UTC_Time, description=self.description, fee=remaining_fee),
    )

@dataclasses.dataclass(kw_only=True)
class Transfer(SourceEvent):
  fee: FiatAsset
  from_platform: CryptoPlatform
  to_platform: CryptoPlatform
  from_wallet: str
  to_wallet: str
  
  @property
  def type(self):
    return SourceEventType.Transfer
  
  def story(self, language="en"):
    if language == "en":
      return f"{self.UTC_Time.isoformat(sep=' ')} transfer from {self.from_platform} to {self.to_platform} wallet '{self.to_wallet}' with fee {self.fee.to_report_str()}"
    if language == "fi":
      return f"{self.UTC_Time.isoformat(sep=' ')} siirretty alustalta {self.from_platform} alustalle {self.to_platform} salkkuun/lompakkoon '{self.to_wallet}' siirtokuluilla {self.fee.to_report_str()}"
    raise Exception(f"Not implemented language: '{language}'")
  
  def split_by_percent(self, percent):
    taken_fee, remaining_fee = self.fee.split_by_percent(percent)
    return (
      Transfer(
        UTC_Time=self.UTC_Time,
        fee=taken_fee,
        from_platform=self.from_platform,
        to_platform=self.to_platform,
        from_wallet=self.from_wallet,
        to_wallet=self.to_wallet
      ),
      Transfer(
        UTC_Time=self.UTC_Time, 
        fee=remaining_fee,
        from_platform=self.from_platform,
        to_platform=self.to_platform,
        from_wallet=self.from_wallet,
        to_wallet=self.to_wallet
      ),
    )

@dataclasses.dataclass
class SourcedAsset:
  batch_id: str
  UTC_Time: datetime.datetime
  asset: Asset
  timeline: list[SourceEvent]

  @property
  def net_worth(self):
    "Initial price for the token"
    if self.asset.type == AssetType.Fiat:
      return self.asset
    source_event = self.timeline[0]
    if isinstance(source_event, Buy):
      return source_event.cost
    elif isinstance(source_event, FuturesRealizedProfit):
      return source_event.net_worth
    elif isinstance(source_event, Reward):
      return source_event.net_worth
    else:
      Exception(f"Unknown lifetime begin event type: {self}")

  def latest_location(self):
    wallet_id = ""
    platform = ""
    for ev in reversed(self.timeline):
      if ev.type == SourceEventType.HandlingFee:
        continue
      elif ev.type == SourceEventType.Buy:
        wallet_id = ev.to_wallet
        platform = ev.platform
      elif ev.type == SourceEventType.Reward:
        wallet_id = ev.to_wallet
        platform = ev.platform
      elif ev.type == SourceEventType.FuturesRealizedProfit:
        wallet_id = ev.to_wallet
        platform = ev.platform
      elif ev.type == SourceEventType.Sell:
        wallet_id = ev.from_wallet
        platform = ev.platform
      elif ev.type == SourceEventType.Transfer:
        wallet_id = ev.to_wallet
        platform = ev.to_platform
      else:
        raise Exception(f"Not implemented: SourceEventType == {ev.type}")
      break
    return wallet_id, platform
  
  def to_decimal_amount(self):
    if self.asset.type == AssetType.Fiat:
      return self.asset.value
    if self.asset.type == AssetType.Crypto:
      return self.asset.value
    if self.asset.type == AssetType.NFT:
      return decimal.Decimal(1)
    raise Exception(f"Not implemented: {self}")

  def split_timeline_by_percent(self, percent: decimal.Decimal):
    taken_timeline: list[SourceEvent] = []
    remaining_timeline: list[SourceEvent] = []
    for sourceEvent in self.timeline:
      taken_part, remaining_part = sourceEvent.split_by_percent(percent)
      taken_timeline.append(taken_part)
      remaining_timeline.append(remaining_part)
    return taken_timeline, remaining_timeline

  def split_by_asset_amount(self, amount_taken: decimal.Decimal):
    if self.asset.type == AssetType.Fiat:
      remaining = FiatAsset(self.asset.coin, self.asset.value - amount_taken)
      taken = FiatAsset(self.asset.coin, amount_taken)
      taken_timeline, remaining_timeline = self.split_timeline_by_percent(percent= amount_taken / self.asset.value)
      return SourcedAsset(self.batch_id, self.UTC_Time, taken, taken_timeline), SourcedAsset(self.batch_id, self.UTC_Time, remaining, remaining_timeline)

    if self.asset.type == AssetType.Crypto:
      remaining = CryptoAsset(self.asset.coin, self.asset.value - amount_taken, self.asset.platform, self.asset.contract_address)
      taken = CryptoAsset(self.asset.coin, amount_taken, self.asset.platform, self.asset.contract_address)
      taken_timeline, remaining_timeline = self.split_timeline_by_percent(percent= amount_taken / self.asset.value)
      return SourcedAsset(self.batch_id, self.UTC_Time, taken, taken_timeline), SourcedAsset(self.batch_id, self.UTC_Time, remaining, remaining_timeline)
    else:
      raise Exception("Not implemented: " + str(self))
  
  def story(self, language="en"):
    return "\r\n".join(map(lambda x: x.story(language), self.timeline))


def add_asset_key_for_tax_events(asset: Asset, wallet: dict[str,deque[SourcedAsset]], keys_by_ticker):
  if asset is None: return
  if asset.type == AssetType.Fiat:
    key = asset.get_complex_key()
    keys_by_ticker.setdefault(asset.get_simple_key(), set()).add(key)
    wallet.setdefault(key, deque())
  elif asset.type == AssetType.Crypto:
    key = asset.get_complex_key()
    keys_by_ticker.setdefault(asset.get_simple_key(), set()).add(key)
    wallet.setdefault(key, deque())
  elif asset.type == AssetType.NFT:
    key = asset.get_complex_key()
    keys_by_ticker.setdefault(asset.get_simple_key(), set()).add(key)
    wallet.setdefault(key, deque())
  else:
    raise Exception("Not implemented")

def iterate_deques_by_time(deqs: list[deque[SourcedAsset]]):
  remaining_deqs = [x for x in deqs if len(x) > 0]
  while len(remaining_deqs) > 0:
    deqs_sorted = sorted(remaining_deqs, key=lambda x: x[0].UTC_Time)
    yield deqs_sorted[0]
    remaining_deqs = [x for x in deqs if len(x) > 0]

def collect_amount_LIFO_from_back_of_deque(time_of_collection, sourcedAssets: deque[SourcedAsset], asset) -> typing.Tuple[deque[SourcedAsset], deque[SourcedAsset]]:
  if asset is None:
    return sourcedAssets, deque()
  sourcedAssets = deque(sourcedAssets)
  if asset.type == AssetType.Fiat:
    collected = deque()
    total_amount = decimal.Decimal('0')
    if asset.value == decimal.Decimal('0'):
      return sourcedAssets, collected

    while len(sourcedAssets) > 0:
      sourcedAsset = sourcedAssets[-1]
      if sourcedAsset.asset.type != asset.type or sourcedAsset.asset.coin != asset.coin:
        raise Exception(f"Not a matching asset: {str(sourcedAsset.asset)} vs {str(asset)}") 
      if total_amount + sourcedAsset.asset.value < asset.value:
        if sourcedAsset.asset.value != decimal.Decimal('0'):
          total_amount += sourcedAsset.asset.value
          collected.appendleft(sourcedAsset)
        sourcedAssets.pop()
      elif total_amount + sourcedAsset.asset.value == asset.value:
        total_amount += sourcedAsset.asset.value
        collected.appendleft(sourcedAsset)
        sourcedAssets.pop()
        break
      else:
        sourcedAssets.pop()
        amount_to_take = asset.value - total_amount
        taken, remaining = sourcedAsset.split_by_asset_amount(amount_to_take)
        total_amount += taken.asset.value
        collected.appendleft(taken)
        sourcedAssets.append(remaining)
        break
    if total_amount < asset.value:
      remaining_asset = FiatAsset(asset.coin, asset.value - total_amount)
      collected.append(SourcedAsset(get_batch_id(), time_of_collection, remaining_asset, []))
    
    return sourcedAssets, collected
  
  if asset.type == AssetType.Crypto:
    collected = deque()
    total_amount = decimal.Decimal('0')
    if asset.value == decimal.Decimal('0'):
      return sourcedAssets, collected

    while len(sourcedAssets) > 0:
      sourcedAsset = sourcedAssets[-1]
      if sourcedAsset.asset.type != asset.type or sourcedAsset.asset.coin != asset.coin:
        raise Exception(f"Not a matching asset: {str(sourcedAsset.asset)} vs {str(asset)}") 
      if total_amount + sourcedAsset.asset.value < asset.value:
        if sourcedAsset.asset.value != decimal.Decimal('0'):
          total_amount += sourcedAsset.asset.value
          collected.appendleft(sourcedAsset)
        sourcedAssets.pop()
      elif total_amount + sourcedAsset.asset.value == asset.value:
        total_amount += sourcedAsset.asset.value
        collected.appendleft(sourcedAsset)
        sourcedAssets.pop()
        break
      else:
        sourcedAssets.pop()
        amount_to_take = asset.value - total_amount
        taken, remaining = sourcedAsset.split_by_asset_amount(amount_to_take)
        total_amount += taken.asset.value
        collected.appendleft(taken)
        sourcedAssets.append(remaining)
        break
    if total_amount < asset.value:
      raise Exception(f"{str(time_of_collection)}: Missing '{asset.get_complex_key()}' from list")
    
    return sourcedAssets, collected
  
  if asset.type == AssetType.NFT:
    collected = deque()
    key = asset.get_complex_key()
    if len(sourcedAssets) == 0:
      raise Exception(f"{str(time_of_collection)}: Missing '{key}' from wallet id '{sourcedAssets}'")
    sourcedAsset = sourcedAssets[0]
    if sourcedAsset.asset.get_complex_key() != asset.get_complex_key():
      raise Exception()
    sourcedAssets.pop()
    collected.append(sourcedAsset)
    return sourcedAssets, collected
    
    
  if asset.type == AssetType.NFT:
    raise Exception("Not implemented NFT")
  raise Exception("Not implemented")


def collect_amount_FIFO_from_wallet(
      time_of_collection: datetime.datetime,
      asset: Asset,
      wallet_id: str,
      wallet: dict[str, deque[SourcedAsset]],
      price_history: PriceHistory,
      allow_negative_crypto_values = False
    ) -> deque[SourcedAsset]:
  if asset is None:
    return deque()
  if asset.type == AssetType.Fiat:
    collected = deque()
    total_amount = decimal.Decimal('0')
    if asset.value == decimal.Decimal('0'):
      return collected
    key = asset.get_complex_key()
    valuegroups: list[deque[SourcedAsset]] = [wallet[key]] if wallet.get(key, None) is not None and len(wallet[key]) > 0 else []

    for group in iterate_deques_by_time(valuegroups):
      sourcedAsset = group[0]
      if sourcedAsset.asset.type != asset.type or sourcedAsset.asset.coin != asset.coin:
        raise Exception(f"Not a matching asset: {str(sourcedAsset.asset)} vs {str(asset)}") 
      if total_amount + sourcedAsset.asset.value < asset.value:
        if sourcedAsset.asset.value != decimal.Decimal('0'):
          total_amount += sourcedAsset.asset.value
          collected.append(sourcedAsset)
        group.popleft()
      elif total_amount + sourcedAsset.asset.value == asset.value:
        total_amount += sourcedAsset.asset.value
        collected.append(sourcedAsset)
        group.popleft()
        break
      else:
        group.popleft()
        amount_to_take = asset.value - total_amount
        taken, remaining = sourcedAsset.split_by_asset_amount(amount_to_take)
        total_amount += taken.asset.value
        collected.append(taken)
        group.appendleft(remaining)
        break
    if total_amount < asset.value:
      remaining_asset = FiatAsset(asset.coin, asset.value - total_amount)
      collected.append(SourcedAsset(get_batch_id(), time_of_collection, remaining_asset, []))
    
    return collected
  
  if asset.type == AssetType.Crypto:
    collected = deque()
    total_amount = decimal.Decimal('0')
    if asset.value == decimal.Decimal('0'):
      return collected
    key = asset.get_complex_key()
    valuegroups: list[deque[SourcedAsset]] = [wallet[key]] if wallet.get(key, None) is not None and len(wallet[key]) > 0 else []

    for group in iterate_deques_by_time(valuegroups):
      sourcedAsset = group[0]
      if sourcedAsset.asset.value < decimal.Decimal('0'):
        group.popleft()
        amount_to_take = asset.value - total_amount
        taken, remaining = sourcedAsset.split_by_asset_amount(amount_to_take)
        total_amount += taken.asset.value
        collected.append(taken)
        group.appendleft(remaining)
        break
      if sourcedAsset.asset.type != asset.type or sourcedAsset.asset.coin != asset.coin:
        raise Exception(f"Not a matching asset: {str(sourcedAsset.asset)} vs {str(asset)}") 
      if total_amount + sourcedAsset.asset.value < asset.value:
        if sourcedAsset.asset.value != decimal.Decimal('0'):
          total_amount += sourcedAsset.asset.value
          collected.append(sourcedAsset)
        group.popleft()
      elif total_amount + sourcedAsset.asset.value == asset.value:
        total_amount += sourcedAsset.asset.value
        collected.append(sourcedAsset)
        group.popleft()
        break
      else:
        group.popleft()
        amount_to_take = asset.value - total_amount
        taken, remaining = sourcedAsset.split_by_asset_amount(amount_to_take)
        total_amount += taken.asset.value
        collected.append(taken)
        group.appendleft(remaining)
        break
    if total_amount < asset.value:
      if not allow_negative_crypto_values:
        print_tax_wallet_balances(wallet_id, wallet)
        print(price_history.get_net_worth_by_latest_registered_price(CryptoAsset(asset.coin, asset.value - total_amount, asset.platform, asset.contract_address)))
        raise Exception(f"{str(time_of_collection)}: Missing '{key}' from wallet id '{wallet_id}': {asset.value - total_amount} of {asset.value}")
      amount_to_take = asset.value - total_amount
      taken, remaining = sourcedAsset.split_by_asset_amount(amount_to_take)
      total_amount += taken.asset.value
      collected.append(taken)
      group.appendleft(remaining)

    return collected
    
  if asset.type == AssetType.NFT:
    collected = deque()
    key = asset.get_complex_key()
    valuegroups: list[deque[SourcedAsset]] = [wallet[key]] if wallet.get(key, None) is not None and len(wallet[key]) > 0 else []
    if len(valuegroups) == 0:
      print_tax_wallet_balances(wallet_id, wallet)
      raise Exception(f"{str(time_of_collection)}: Missing '{key}' from wallet id '{wallet_id}'")
    sourcedAsset = valuegroups[0][0]
    if sourcedAsset.asset.get_complex_key() != asset.get_complex_key():
      raise Exception()
    valuegroups[0].popleft()
    collected.append(sourcedAsset)
    return collected
    
  raise Exception("Not implemented")


def merge_by_time(d1: deque[SourcedAsset], d2: deque[SourcedAsset]):
  merged = deque()
  if len(d2) == 1:
    if len(d1) == 0:
      return d2
    elif len(d1) > 0:
      if d2[0].UTC_Time > d1[-1].UTC_Time:
        d1.append(d2[0])
        return d1
  for d in iterate_deques_by_time([d1,d2]):
    merged.append(d.popleft())
  return merged

def print_tax_wallet_balances(wallet_id, wallet):
  amounts = []
  print(wallet_id)
  for k in wallet:
    # if "BNB" in k:
      amount = decimal.Decimal('0')
      for timed in wallet[k]:
        if timed.asset.type != AssetType.NFT:
          amount += timed.asset.value
        else:
          amount = timed.asset
      
      amounts.append([k,amount])
  for k, amount in sorted(amounts, key=lambda x:x[0]):
    print("  ", k, amount)

class TaxEventType:
  Transfer = "transfer"
  SellCryptoWithRealCostAndFees = "sell_crypto_with_real_cost_and_fees"
  SellCryptoWithAssumedCost20Percent = "sell_crypto_with_assumed_cost_20" # hankintameno-olettama 20 %, owned < 10 years
  SellCryptoWithAssumedCost40Percent = "sell_crypto_with_assumed_cost_40" # hankintameno-olettama 40 %, owned >= 10 years
  BuyCrypto = "buy_crypto"
  CryptoReward = "crypto_reward"
  FuturesFee = "futures_fee"
  FuturesRealizedProfit = "futures_realized_profit"
  FuturesRealizedLoss = "futures_realized_loss"

@dataclasses.dataclass(kw_only=True)
class TaxEvent:
  wallet_id: str
  UTC_Time: datetime.datetime

  @property
  def type(self):
    raise Exception("Not implemented")

@dataclasses.dataclass
class TaxSellWithRealCostAndFees(TaxEvent):
  UTC_Time: datetime.datetime
  Acquired_UTC_Time: datetime.datetime
  asset: SourcedAsset
  buy_fee: FiatAsset
  cost_basis: FiatAsset
  fiat_revenue: FiatAsset
  sell_fee: FiatAsset
  collected_fees: FiatAsset
  assumed_cost_basis: FiatAsset
  realized_profit_or_loss: FiatAsset

  @property
  def type(self):
    return TaxEventType.SellCryptoWithRealCostAndFees

  def taxable_with_real_cost(self):
    return self.fiat_revenue - self.cost_basis - self.buy_fee - self.collected_fees - self.fee_for_amount

@dataclasses.dataclass
class TaxSellCryptoWithAssumedCost20Percent(TaxEvent):
  UTC_Time: datetime.datetime
  Acquired_UTC_Time: datetime.datetime
  asset: SourcedAsset
  buy_fee: FiatAsset
  cost_basis: FiatAsset
  fiat_revenue: FiatAsset
  sell_fee: FiatAsset
  collected_fees: FiatAsset
  assumed_cost_basis: FiatAsset
  realized_profit_or_loss: FiatAsset

  @property
  def type(self):
    return TaxEventType.SellCryptoWithAssumedCost20Percent

  def taxable_with_real_cost(self):
    return self.fiat_revenue - self.cost_basis - self.buy_fee - self.collected_fees - self.fee_for_amount

@dataclasses.dataclass
class TaxSellCryptoWithAssumedCost40Percent(TaxEvent):
  UTC_Time: datetime.datetime
  Acquired_UTC_Time: datetime.datetime
  asset: SourcedAsset
  buy_fee: FiatAsset
  cost_basis: FiatAsset
  fiat_revenue: FiatAsset
  sell_fee: FiatAsset
  collected_fees: FiatAsset
  assumed_cost_basis: FiatAsset
  realized_profit_or_loss: FiatAsset

  @property
  def type(self):
    return TaxEventType.SellCryptoWithAssumedCost40Percent

  def taxable_with_real_cost(self):
    return self.fiat_revenue - self.cost_basis - self.buy_fee - self.collected_fees - self.fee_for_amount

@dataclasses.dataclass
class TaxReward(TaxEvent):
  UTC_Time: datetime.datetime
  asset: SourcedAsset
  cost_basis: FiatAsset
  realized_profit_or_loss: FiatAsset

  @property
  def type(self):
    return TaxEventType.CryptoReward

@dataclasses.dataclass
class TaxBuy(TaxEvent):
  UTC_Time: datetime.datetime
  asset: SourcedAsset

  @property
  def type(self):
    return TaxEventType.BuyCrypto

@dataclasses.dataclass
class TaxFuturesFee(TaxEvent):
  UTC_Time: datetime.datetime
  asset: SourcedAsset
  cost_basis: FiatAsset
  realized_profit_or_loss: FiatAsset

  @property
  def type(self):
    return TaxEventType.FuturesFee

@dataclasses.dataclass
class TaxFuturesRealizedProfit(TaxEvent):
  UTC_Time: datetime.datetime
  asset: SourcedAsset
  cost_basis: FiatAsset
  realized_profit_or_loss: FiatAsset

  @property
  def type(self):
    return TaxEventType.FuturesRealizedProfit

@dataclasses.dataclass
class TaxFuturesRealizedLoss(TaxEvent):
  UTC_Time: datetime.datetime
  asset: SourcedAsset
  cost_basis: FiatAsset
  realized_profit_or_loss: FiatAsset

  @property
  def type(self):
    return TaxEventType.FuturesRealizedLoss

def delta_is_over_10_years(date1: datetime.datetime, date2: datetime.datetime):
  years = date1.year - date2.year
  if years > 10:
    return True
  if date1 - date2 > datetime.timedelta(days=365.25*10):
    return True
  return False


def tax_sell_crypto_to_fiat(tax_events, wallet_id, utc_time: datetime.datetime, sold_crypto: deque[SourcedAsset], fiat_revenue: FiatAsset, sale_fee: FiatAsset = FiatAsset("EUR", decimal.Decimal('0'))):
  is_nft = False
  amounts = []
  for x in sold_crypto:
    if x.asset.type == AssetType.NFT:
      amounts.append(x.to_decimal_amount())
      is_nft = True
    else:
      amounts.append(x.to_decimal_amount())
  if len(amounts) == 0:
    return
  if is_nft and len(sold_crypto) > 1:
    raise Exception("Cannot realize multiple NFT in a single tax sell")
  eur_fiat_revenue = get_EUR_price_for_asset(utc_time, fiat_revenue).as_approximate()
  eur_sale_fee = get_EUR_price_for_asset(utc_time, sale_fee).as_approximate()

  for sold_amount, fiat_revenue_for_amount, fee_for_amount in zip(
    sold_crypto,
    eur_fiat_revenue.split_by_amounts(amounts),
    eur_sale_fee.split_by_amounts(amounts)
  ):
    wallet, platform = sold_amount.latest_location()
    if wallet != wallet_id:
      raise Exception(f"Sale location does not match source: '{wallet}' != '{wallet_id}', {sold_amount}")
    sold_amount.timeline.append(Sell(UTC_Time=utc_time, revenue=fiat_revenue_for_amount, fee=fee_for_amount, platform=platform, from_wallet=wallet_id))

    sold_amount_cost_basis = FiatAsset("EUR", decimal.Decimal(0))
    buy_fee = FiatAsset("EUR", decimal.Decimal(0))
    if len(sold_amount.timeline) == 0:
      raise Exception(f"Unsourced asset: {sold_amount}")
    source_begin_event = sold_amount.timeline[0]
    if source_begin_event.type not in [SourceEventType.Buy, SourceEventType.Reward, SourceEventType.FuturesRealizedProfit]:
      raise Exception(f"Unknown lifetime begin source event type: {sold_amount}")
    if isinstance(source_begin_event, Buy):
      sold_amount_cost_basis = source_begin_event.cost
      buy_fee = source_begin_event.fee
    elif isinstance(source_begin_event, Reward):
      sold_amount_cost_basis = source_begin_event.net_worth
    elif isinstance(source_begin_event, FuturesRealizedProfit):
      sold_amount_cost_basis = source_begin_event.net_worth
    
    collected_fees = FiatAsset("EUR", decimal.Decimal(0))

    for ev in sold_amount.timeline[1:-1]: # skip buy/reward and sell
      if ev.type == SourceEventType.HandlingFee:
        collected_fees += ev.fee
      elif ev.type == SourceEventType.Transfer:
        collected_fees += ev.fee
      else:
        raise Exception(f"Not implemented source event type: {ev}\n  {sold_amount}")

    taxable_with_real_cost = fiat_revenue_for_amount - sold_amount_cost_basis - buy_fee - collected_fees - fee_for_amount
    assumed_cost = FiatAsset("EUR", decimal.Decimal(0))
    if delta_is_over_10_years(utc_time, sold_amount.UTC_Time):
      assumed_cost = (fiat_revenue_for_amount * decimal.Decimal('0.40')).as_approximate()
      taxable_with_assumed_cost = fiat_revenue_for_amount - assumed_cost
      if taxable_with_assumed_cost < taxable_with_real_cost:
        tax_events.append(TaxSellCryptoWithAssumedCost40Percent(
          wallet_id=wallet_id,
          UTC_Time=utc_time,
          Acquired_UTC_Time=sold_amount.UTC_Time,
          asset=sold_amount,
          buy_fee=buy_fee,
          cost_basis=sold_amount_cost_basis,
          fiat_revenue=fiat_revenue_for_amount,
          collected_fees=collected_fees,
          sell_fee=fee_for_amount,
          assumed_cost_basis=assumed_cost,
          realized_profit_or_loss=taxable_with_assumed_cost
        ))
        continue
    else:
      assumed_cost = (fiat_revenue_for_amount * decimal.Decimal('0.20')).as_approximate()
      taxable_with_assumed_cost = fiat_revenue_for_amount - assumed_cost
      if taxable_with_assumed_cost < taxable_with_real_cost:
        tax_events.append(TaxSellCryptoWithAssumedCost20Percent(
          wallet_id=wallet_id,
          UTC_Time=utc_time,
          Acquired_UTC_Time=sold_amount.UTC_Time,
          asset=sold_amount,
          buy_fee=buy_fee,
          cost_basis=sold_amount_cost_basis,
          fiat_revenue=fiat_revenue_for_amount,
          collected_fees=collected_fees,
          sell_fee=fee_for_amount,
          assumed_cost_basis=assumed_cost,
          realized_profit_or_loss=taxable_with_assumed_cost
        ))
        continue
    tax_events.append(TaxSellWithRealCostAndFees(
      wallet_id=wallet_id,
      UTC_Time=utc_time,
      Acquired_UTC_Time=sold_amount.UTC_Time,
      asset=sold_amount,
      buy_fee=buy_fee,
      cost_basis=sold_amount_cost_basis,
      fiat_revenue=fiat_revenue_for_amount,
      collected_fees=collected_fees,
      sell_fee=fee_for_amount,
      assumed_cost_basis=assumed_cost,
      realized_profit_or_loss=taxable_with_real_cost
    ))
  return eur_fiat_revenue.split_by_amounts(amounts), eur_sale_fee.split_by_amounts(amounts)


def tax_buy_crypto_with_fiat( tax_events, wallet_id: str, utc_time: datetime.datetime, bought_crypto: CryptoAsset | NFTAsset, paid_in_fiat: FiatAsset | deque[SourcedAsset], buy_fee: FiatAsset | deque[SourcedAsset] = FiatAsset("EUR", decimal.Decimal('0'))):
  paid = FiatAsset("EUR", decimal.Decimal('0'))
  if isinstance(paid_in_fiat, deque):
    for fiat_timed in paid_in_fiat:
      fiat = fiat_timed.asset
      paid += get_EUR_price_for_coin(utc_time, fiat.coin, fiat.value).as_approximate()
  else:
    paid = get_EUR_price_for_coin(utc_time, paid_in_fiat.coin, paid_in_fiat.value).as_approximate()
  fee = FiatAsset("EUR", decimal.Decimal('0'))
  if isinstance(buy_fee, deque):
    for fiat_timed in buy_fee:
      fiat = fiat_timed.asset
      fee += get_EUR_price_for_coin(utc_time, fiat.coin, fiat.value).as_approximate()
  else:
    fee = get_EUR_price_for_coin(utc_time, buy_fee.coin, buy_fee.value).as_approximate()

  sourced_asset = SourcedAsset(
    get_batch_id(), 
    utc_time,
    bought_crypto,
    [Buy(UTC_Time=utc_time, cost=paid, fee=fee, platform=bought_crypto.platform, to_wallet=wallet_id)]
  )
  tax_events.append(TaxBuy(
    UTC_Time=utc_time,
    asset=sourced_asset,
    wallet_id=wallet_id,
  ))
  return sourced_asset

def append_transfer_events(utc_time: datetime.datetime, crypto_amounts: typing.Iterable[SourcedAsset], fee: FiatAsset, from_platform: str, to_platform: str, from_wallet: str, to_wallet: str):
  fee_amounts = (fee.as_approximate()).split_by_amounts(list(map(lambda x: x.to_decimal_amount(), crypto_amounts)))
  for crypto_amount, fee_by_amount in zip(crypto_amounts, fee_amounts):
    crypto_amount.timeline.append(Transfer(
      UTC_Time=utc_time,
      fee=fee_by_amount,
      from_platform=from_platform,
      to_platform=to_platform,
      from_wallet=from_wallet,
      to_wallet=to_wallet,
    ))

def calculate_tax_report(
    transactions: list[Transaction],
    output_directory = "./",
    report_begin_date: datetime.datetime = datetime.datetime.fromtimestamp(0, datetime.timezone.utc),
    report_end_date: datetime.datetime= datetime.datetime.fromtimestamp(0, datetime.timezone.utc),
    tax_report_file_name: str = "tax_report.csv",  
    report_language = "en",
  ):
  
  TAX_REPORT_FILE = f"{output_directory}/{tax_report_file_name}"
  UNKNOWN_SENDS_FILE = f"{output_directory}/tax_unknown_sends.json"
  UNKNOWN_RECEIVES_FILE = f"{output_directory}/tax_unknown_receives.json"
  unknown_sends_jsons = []
  unknown_receives_jsons = []
  price_history = PriceHistory()
  wallets: dict[str, dict[str, deque[SourcedAsset]]] = {}
  tax_events = []
  keys_by_ticker = {}
  for tr in filter(lambda x: x.UTC_Time < report_end_date, sorted(transactions, key=lambda x: x.UTC_Time)):
    # print(tr.UTC_Time)
    sent_wallet = {}
    received_wallet = {}
    fee_wallet = {}
    if tr.sent_wallet_id != "":
      sent_wallet = wallets.setdefault(tr.sent_wallet_id, {})
      add_asset_key_for_tax_events(tr.sent, sent_wallet, keys_by_ticker)
      if tr.sent_net_worth is not None and tr.sent_net_worth.value != decimal.Decimal('0'):
        price_history.register_price(tr.UTC_Time, tr.sent, tr.sent_net_worth)
    if tr.received_wallet_id != "":
      received_wallet = wallets.setdefault(tr.received_wallet_id, {})
      add_asset_key_for_tax_events(tr.received, received_wallet, keys_by_ticker)
      if tr.received_net_worth is not None and tr.received_net_worth.value > decimal.Decimal('0'):
        price_history.register_price(tr.UTC_Time, tr.received, tr.received_net_worth)
    if tr.fee_wallet_id != "":
      fee_wallet = wallets.setdefault(tr.fee_wallet_id, {})
      add_asset_key_for_tax_events(tr.fee, fee_wallet, keys_by_ticker)
      if tr.fee_net_worth is not None and tr.fee_net_worth.value > decimal.Decimal('0'):
        price_history.register_price(tr.UTC_Time, tr.fee, tr.fee_net_worth)

    if False:
      pass
    elif tr.type == TransactionType.Transfer:
      if tr.fee_included_in_sent:
        sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
        first_received_amounts, final_received_amounts = collect_amount_LIFO_from_back_of_deque(tr.UTC_Time, sent_amounts, tr.received)
        if tr.sent.type != AssetType.Fiat:
          tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, first_received_amounts, tr.fee_net_worth)

        if tr.sent.type != AssetType.Fiat:
          append_transfer_events(tr.UTC_Time, final_paid_amounts, tr.fee_net_worth, tr.sent.platform, tr.received.platform, tr.sent_wallet_id, tr.received_wallet_id)
        received_key = tr.received.get_complex_key()
        received_wallet[received_key] = merge_by_time(received_wallet[received_key], final_received_amounts)

      elif tr.fee_included_in_received:
        sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
        first_received_amounts, last_received_amounts = collect_amount_LIFO_from_back_of_deque(tr.UTC_Time, sent_amounts, tr.received)
        if len(first_received_amounts) != 0:
          raise Exception("Sent more than received: " + str(tr) + " " + str(list(first_received_amounts)))
        if tr.sent.type != AssetType.Fiat:
          append_transfer_events(tr.UTC_Time, last_received_amounts, tr.fee_net_worth, tr.sent.platform, tr.received.platform, tr.sent_wallet_id, tr.received_wallet_id)
        received_key = tr.received.get_complex_key()
        received_wallet[received_key] = merge_by_time(received_wallet[received_key], last_received_amounts)
        # collect after insert, since may be included in received or taken from earlier amounts
        fee_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.fee, tr.fee_wallet_id, fee_wallet, price_history)
        if tr.fee.type != AssetType.Fiat:
          tax_sell_crypto_to_fiat(tax_events, tr.fee_wallet_id, tr.UTC_Time, fee_amounts, tr.fee_net_worth)

      else:
        sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
        fee_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.fee, tr.fee_wallet_id, fee_wallet, price_history)
        first_received_amounts, final_received_amounts = collect_amount_LIFO_from_back_of_deque(tr.UTC_Time, sent_amounts, tr.received)
        total_fee_worth = get_EUR_price_for_asset(tr.UTC_Time, tr.fee_net_worth)
        if tr.fee.type != AssetType.Fiat:
          tax_sell_crypto_to_fiat(tax_events, tr.fee_wallet_id, tr.UTC_Time, fee_amounts, tr.fee_net_worth)
        if tr.sent.type != AssetType.Fiat:
          lost_amount_worth = abs(get_EUR_price_for_coin(tr.UTC_Time, tr.sent_net_worth.coin, tr.sent_net_worth.value)
                                  - get_EUR_price_for_coin(tr.UTC_Time, tr.received_net_worth.coin, tr.received_net_worth.value))
          total_fee_worth += lost_amount_worth
          tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, first_received_amounts, lost_amount_worth)

        if tr.sent.type != AssetType.Fiat:
          append_transfer_events(tr.UTC_Time, final_received_amounts, total_fee_worth, tr.sent.platform, tr.received.platform, tr.sent_wallet_id, tr.received_wallet_id)
        received_key = tr.received.get_complex_key()
        received_wallet[received_key] = merge_by_time(received_wallet[received_key], final_received_amounts)

    elif tr.type == TransactionType.Buy:
      if tr.fee_included_in_sent:
        sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
        fee_amounts, paid_sent_amounts = collect_amount_LIFO_from_back_of_deque(tr.UTC_Time, sent_amounts, tr.fee)

        if tr.received_net_worth is None:
          raise Exception("None price: " + str(tr))
        received_amount = tax_buy_crypto_with_fiat(tax_events, tr.received_wallet_id, tr.UTC_Time, tr.received, paid_sent_amounts, fee_amounts)
        received_key = tr.received.get_complex_key()
        received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))
      elif tr.fee_included_in_received:
        if tr.received_net_worth is None:
          raise Exception("None price: " + str(tr))

        sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
        received_amount = tax_buy_crypto_with_fiat( tax_events,tr.received_wallet_id, tr.UTC_Time, tr.received - tr.fee, tr.received_net_worth- tr.fee_net_worth, tr.fee_net_worth)
        received_key = tr.received.get_complex_key()
        received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

      else:
        sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
        fee_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.fee, tr.fee_wallet_id, fee_wallet, price_history)
        
        if tr.received_net_worth is None:
          raise Exception("None price: " + str(tr))
        if tr.fee.type != AssetType.Fiat and tr.fee_net_worth is None:
          raise Exception("None price: " + str(tr))
        if tr.fee.type == AssetType.Crypto:
          tax_sell_crypto_to_fiat(tax_events, tr.fee_wallet_id, tr.UTC_Time, fee_amounts, tr.fee_net_worth)
        received_amount = tax_buy_crypto_with_fiat(tax_events, tr.received_wallet_id, tr.UTC_Time, tr.received, tr.sent, tr.fee_net_worth)
        received_key = tr.received.get_complex_key()
        received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

    elif tr.type == TransactionType.Sell:
      if tr.fee_included_in_sent:
        raise Exception("Not implemented")
      elif tr.fee_included_in_received:
        raise Exception("Not implemented")
      else:
        if tr.sent_net_worth is None:
          raise Exception("None price: " + str(tr))
        if tr.fee is not None and tr.fee.type != AssetType.Fiat and tr.fee.value > decimal.Decimal('0') and tr.fee_net_worth is None:
          raise Exception("None price: " + str(tr))
        if tr.received.type != AssetType.Fiat:
          raise Exception("Sell received not fiat: " + str(tr))
        sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
        fee_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.fee, tr.fee_wallet_id, fee_wallet, price_history)
        if tr.fee.type != AssetType.Fiat:
          tax_sell_crypto_to_fiat(tax_events, tr.fee_wallet_id, tr.UTC_Time, fee_amounts, tr.fee_net_worth)

        tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, tr.sent_net_worth, tr.fee_net_worth)

        received_amount = SourcedAsset(get_batch_id(), tr.UTC_Time, tr.received, [])
        received_key = tr.received.get_complex_key()
        received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))
        
        
    elif tr.type == TransactionType.Trade:
      if tr.fee_included_in_sent:
        if tr.sent_net_worth is None:
          raise Exception("None price: " + str(tr))
        if tr.received_net_worth is None:
          raise Exception("None price: " + str(tr))
        if tr.fee is not None and tr.fee.type != AssetType.Fiat and tr.fee.value > decimal.Decimal('0') and tr.fee_net_worth is None:
          raise Exception("None price: " + str(tr))
        sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
        fee_amounts, final_paid_amounts = collect_amount_LIFO_from_back_of_deque(tr.UTC_Time, sent_amounts, tr.fee)

        tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, tr.sent_net_worth)

        received_amount = tax_buy_crypto_with_fiat(tax_events, tr.received_wallet_id, tr.UTC_Time, tr.received, tr.sent_net_worth - tr.fee_net_worth, tr.fee_net_worth)
        received_key = tr.received.get_complex_key()
        received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

      elif tr.fee_included_in_received:
        if tr.sent_net_worth is None:
          raise Exception("None price: " + str(tr))
        if tr.received_net_worth is None:
          raise Exception("None price: " + str(tr))
        if tr.fee is not None and tr.fee.type != AssetType.Fiat and tr.fee.value > decimal.Decimal('0') and tr.fee_net_worth is None:
          raise Exception("None price: " + str(tr))
        sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
        tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, tr.sent_net_worth)

        received_amount = None
        if tr.fee is None:
          received_amount = tax_buy_crypto_with_fiat(tax_events, tr.received_wallet_id, tr.UTC_Time, tr.received, tr.sent_net_worth)
        else:
          received_amount = tax_buy_crypto_with_fiat(tax_events, tr.received_wallet_id, tr.UTC_Time, tr.received - tr.fee, tr.sent_net_worth)
        received_key = tr.received.get_complex_key()
        received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

      else:
        if tr.sent_net_worth is None:
          print(f"WARN: taking last price for {str(tr.id)} sent token {str(tr.sent)}")
          amounts = sent_wallet[tr.sent.get_complex_key()]
          if len(amounts) == 0:
            raise Exception("None price: " + str(tr))
          worth = amounts[-1].net_worth
          value = amounts[-1].asset.value
          price = worth / value
          new_net_worth = (price * tr.sent.value).as_approximate()
          print(f"  = {new_net_worth}")
          tr.sent_net_worth = new_net_worth
        if tr.received_net_worth is None:
          print(f"WARN: taking sent_net_worth for {str(tr.id)} received token {str(tr.received)}")
          print(f"  = {tr.sent_net_worth}")
          tr.received_net_worth = tr.sent_net_worth
        if tr.fee is not None and tr.fee.type != AssetType.Fiat and tr.fee.value > decimal.Decimal('0') and tr.fee_net_worth is None:
          raise Exception("None price: " + str(tr))

        sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
        tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, tr.sent_net_worth)

        received_amount = tax_buy_crypto_with_fiat(tax_events, tr.received_wallet_id, tr.UTC_Time, tr.received, tr.received_net_worth, tr.fee_net_worth)
        received_key = tr.received.get_complex_key()
        received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))
        fee_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.fee, tr.fee_wallet_id, fee_wallet, price_history)
        if tr.fee.type != AssetType.Fiat:
          tax_sell_crypto_to_fiat(tax_events, tr.fee_wallet_id, tr.UTC_Time, fee_amounts, tr.fee_net_worth)

        
    elif tr.type == TransactionType.UnknownSend:
      print(f"WARN: UNKNOWN SEND, MIGHT BE MISSING A SOURCE; CHECK! realizing profit/loss for {str(tr.id)} sent token {str(tr.sent)}")
      if tr.sent_net_worth is None:
        raise Exception("None price: " + str(tr))
      sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
      tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, tr.sent_net_worth)
      fee_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.fee, tr.fee_wallet_id, fee_wallet, price_history)
      unknown_sends_jsons.append(tr.to_json_obj())
      # raise Exception("Unknown send: " + json.dumps(tr.to_json_obj(), indent=2))

    elif tr.type == TransactionType.UnknownReceive:
      print(f"WARN: UNKNOWN RECEIVE, CAN BE A REWARD, MIGHT BE MISSING A SOURCE; CHECK! Marking down as a buy with fiat for {str(tr.id)} received token {str(tr.received)}")
      if tr.received_net_worth is None:
        raise Exception("None price: " + str(tr))
      received_amount = tax_buy_crypto_with_fiat(tax_events, tr.received_wallet_id, tr.UTC_Time, tr.received, tr.received_net_worth)
      received_key = tr.received.get_complex_key()
      received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))
      unknown_receives_jsons.append(tr.to_json_obj())

    elif tr.type == TransactionType.Reward:
      if tr.received_net_worth is None:
        print(f"WARN: taking last price for {str(tr.id)} received token {str(tr.received)}")
        net_worth = price_history.get_net_worth_by_latest_registered_price(tr.received)
        if net_worth is None:
          raise Exception("None price: " + str(tr))
        tr.received_net_worth = net_worth

      received_amount = SourcedAsset(
        get_batch_id(), 
        tr.UTC_Time,
        tr.received,
        [Reward(UTC_Time=tr.UTC_Time, net_worth=get_EUR_price_for_asset(tr.UTC_Time, tr.received_net_worth).as_approximate(), platform=tr.received.platform, to_wallet=tr.received_wallet_id)]
      )
      tax_events.append(TaxReward(
        wallet_id=tr.received_wallet_id,
        UTC_Time=tr.UTC_Time,
        asset=received_amount,
        cost_basis=received_amount.timeline[0].net_worth,
        realized_profit_or_loss=received_amount.timeline[0].net_worth,
      ))
      received_key = tr.received.get_complex_key()
      received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

    elif tr.type == TransactionType.Airdrop:
      if tr.received_net_worth is None:
        raise Exception("None price: " + str(tr))
      received_amount = SourcedAsset(
        get_batch_id(), 
        tr.UTC_Time,
        tr.received,
        [Reward(UTC_Time=tr.UTC_Time, net_worth=get_EUR_price_for_asset(tr.UTC_Time, tr.received_net_worth).as_approximate(), platform=tr.received.platform, to_wallet=tr.received_wallet_id)]
      )
      tax_events.append(TaxReward(
        wallet_id=tr.received_wallet_id,
        UTC_Time=tr.UTC_Time,
        asset=received_amount,
        cost_basis=received_amount.timeline[0].net_worth,
        realized_profit_or_loss=received_amount.timeline[0].net_worth,
      ))
      received_key = tr.received.get_complex_key()
      received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

    elif tr.type == TransactionType.RewardReversal:
      if tr.sent_net_worth is None:
        raise Exception("None price: " + str(tr))
      sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
      tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, FiatAsset("EUR", decimal.Decimal('0')))
      
    elif tr.type == TransactionType.Rebate:
      if tr.received_net_worth is None:
        raise Exception("None price: " + str(tr))
      received_amount = SourcedAsset(
        get_batch_id(), 
        tr.UTC_Time,
        tr.received,
        [Reward(
          UTC_Time=tr.UTC_Time,
          net_worth=get_EUR_price_for_asset(tr.UTC_Time, tr.received_net_worth).as_approximate(),
          platform="" if tr.received.type == AssetType.Fiat else tr.received.platform,
          to_wallet=tr.received_wallet_id
        )]
      )
      tax_events.append(TaxReward(
        wallet_id=tr.received_wallet_id,
        UTC_Time=tr.UTC_Time,
        asset=received_amount,
        cost_basis=received_amount.timeline[0].net_worth,
        realized_profit_or_loss=received_amount.timeline[0].net_worth,
      ))
      received_key = tr.received.get_complex_key()
      received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

    elif tr.type == TransactionType.FuturesFee:
      if tr.sent_net_worth is None:
        raise Exception("None price: " + str(tr))
      sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
      eur_cost_bases, fees_ignored = tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, tr.sent_net_worth)
      for sent_amount, eur_cost_basis in zip(sent_amounts, eur_cost_bases):
        tax_events.append(TaxFuturesFee(
          wallet_id=tr.sent_wallet_id,
          UTC_Time=tr.UTC_Time,
          asset=sent_amount,
          cost_basis= eur_cost_basis,
          realized_profit_or_loss=-eur_cost_basis
        ))

    elif tr.type == TransactionType.FuturesRealizedLoss:
      if tr.sent_net_worth is None:
        raise Exception("None price: " + str(tr))
      sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
      eur_cost_bases, fees_ignored = tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, tr.sent_net_worth)
      for sent_amount, eur_cost_basis in zip(sent_amounts, eur_cost_bases):
        tax_events.append(TaxFuturesRealizedLoss(
          wallet_id=tr.sent_wallet_id,
          UTC_Time=tr.UTC_Time,
          asset=sent_amount,
          cost_basis= eur_cost_basis,
          realized_profit_or_loss=-eur_cost_basis
        ))

    elif tr.type == TransactionType.FuturesRealizedProfit:
      if tr.received_net_worth is None:
        raise Exception("None price: " + str(tr))
      received_amount = SourcedAsset(
        get_batch_id(), 
        tr.UTC_Time,
        tr.received,
        [FuturesRealizedProfit(UTC_Time=tr.UTC_Time, net_worth=get_EUR_price_for_asset(tr.UTC_Time, tr.received_net_worth).as_approximate(), platform=tr.received.platform, to_wallet=tr.received_wallet_id)]
      )
      tax_events.append(TaxFuturesRealizedProfit(
        wallet_id=tr.received_wallet_id,
        UTC_Time=tr.UTC_Time,
        asset=received_amount,
        cost_basis= received_amount.timeline[0].net_worth,
        realized_profit_or_loss=received_amount.timeline[0].net_worth
      ))
      received_key = tr.received.get_complex_key()
      received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

    elif tr.type == TransactionType.FuturesOtherProfit:
      if tr.received_net_worth is None:
        raise Exception("None price: " + str(tr))
      received_amount = SourcedAsset(
        get_batch_id(), 
        tr.UTC_Time,
        tr.received,
        [FuturesRealizedProfit(UTC_Time=tr.UTC_Time, net_worth= get_EUR_price_for_asset(tr.UTC_Time, tr.received_net_worth).as_approximate(), platform=tr.received.platform, to_wallet=tr.received_wallet_id)]
      )
      tax_events.append(TaxFuturesRealizedProfit(
        wallet_id=tr.received_wallet_id,
        UTC_Time=tr.UTC_Time,
        asset=received_amount,
        cost_basis= received_amount.timeline[0].net_worth,
        realized_profit_or_loss=received_amount.timeline[0].net_worth
      ))
      received_key = tr.received.get_complex_key()
      received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

    elif tr.type == TransactionType.Rebrand:
      if tr.sent_net_worth is None:
        print(f"WARN: taking last price for {str(tr.id)} sent token {str(tr.sent)}")
        amounts = sent_wallet[tr.sent.get_complex_key()]
        if len(amounts) == 0:
          raise Exception("None price: " + str(tr))
        worth = amounts[-1].net_worth
        value = amounts[-1].asset.value
        price = worth / value
        new_net_worth = (price * tr.sent.value).as_approximate()
        print(f"  = {new_net_worth}")
        tr.sent_net_worth = new_net_worth
      if tr.received_net_worth is None:
        print(f"WARN: taking sent_net_worth for {str(tr.id)} received token {str(tr.received)}")
        print(f"  = {tr.sent_net_worth}")
        tr.received_net_worth = tr.sent_net_worth
      sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
      tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, tr.sent_net_worth)

      received_amount = tax_buy_crypto_with_fiat(tax_events, tr.received_wallet_id, tr.UTC_Time, tr.received, tr.received_net_worth)
      received_key = tr.received.get_complex_key()
      received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

    elif tr.type == TransactionType.ServiceBuy:
      if tr.sent_net_worth is None:
        raise Exception("None price: " + str(tr))
      sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
      if tr.sent.type != AssetType.Fiat:
        tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, tr.sent_net_worth)

    elif tr.type == TransactionType.ApproveContract:
      if tr.fee_net_worth is None:
        raise Exception("None price: " + str(tr))
      fee_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.fee, tr.fee_wallet_id, fee_wallet, price_history)
      tax_sell_crypto_to_fiat(tax_events, tr.fee_wallet_id, tr.UTC_Time, fee_amounts, tr.fee_net_worth)

    elif tr.type == TransactionType.ChainActionFee:
      if tr.fee_net_worth is None:
        raise Exception("None price: " + str(tr))
      fee_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.fee, tr.fee_wallet_id, fee_wallet, price_history)
      tax_sell_crypto_to_fiat(tax_events, tr.fee_wallet_id, tr.UTC_Time, fee_amounts, tr.fee_net_worth)
      if tr.sent is not None:
        if tr.sent_net_worth is None:
          print(f"WARN: taking last price for {str(tr.id)} sent token {str(tr.sent)}")
          amounts = sent_wallet[tr.sent.get_complex_key()]
          if len(amounts) == 0:
            raise Exception("None price: " + str(tr))
          worth = amounts[-1].net_worth
          value = amounts[-1].asset.value
          price = worth / value
          new_net_worth = (price * tr.sent.value).as_approximate()
          print(f"  = {new_net_worth}")
          tr.sent_net_worth = new_net_worth
        sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
        tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, tr.sent_net_worth)
      if tr.received is not None:
        if tr.received_net_worth is None and tr.sent_net_worth is not None:
          print(f"WARN: taking sent_net_worth for {str(tr.id)} received token {str(tr.received)}")
          print(f"  = {tr.sent_net_worth}")
          tr.received_net_worth = tr.sent_net_worth
        received_amount = tax_buy_crypto_with_fiat(tax_events,tr.received_wallet_id, tr.UTC_Time, tr.received, tr.received_net_worth, tr.fee_net_worth)
        received_key = tr.received.get_complex_key()
        received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

    elif tr.type == TransactionType.MintNFT:
      if tr.sent_net_worth is None:
        raise Exception("None price: " + str(tr))
      if tr.received_net_worth is None:
        raise Exception("None price: " + str(tr))
      sent_amounts = collect_amount_FIFO_from_wallet(tr.UTC_Time, tr.sent, tr.sent_wallet_id, sent_wallet, price_history)
      tax_sell_crypto_to_fiat(tax_events, tr.sent_wallet_id, tr.UTC_Time, sent_amounts, tr.sent_net_worth)

      received_amount = tax_buy_crypto_with_fiat(tax_events,tr.received_wallet_id, tr.UTC_Time, tr.received, tr.received_net_worth)
      received_key = tr.received.get_complex_key()
      received_wallet[received_key] = merge_by_time(received_wallet[received_key], deque([received_amount]))

      
    # elif tr.type == TransactionType.GiftSend:
    # elif tr.type == TransactionType.GiftReceive:
    # elif tr.type == TransactionType.HardFork:
    else:
      raise Exception(f"Not implemented: TransactionType == '{tr.type}': {str(tr)}")
  
  with open(UNKNOWN_SENDS_FILE, "w", encoding="utf8") as out_file:
    json.dump(unknown_sends_jsons, out_file, indent=2)
  with open(UNKNOWN_RECEIVES_FILE, "w", encoding="utf8") as out_file:
    json.dump(unknown_receives_jsons, out_file, indent=2)

  for k in wallets:
    print()
    print_tax_wallet_balances(k, wallets[k])
  
  sold_at_profit = FiatAsset("EUR", decimal.Decimal('0'))
  sold_at_profit_sellingprice = FiatAsset("EUR", decimal.Decimal('0'))
  sold_at_profit_acquisitionprice = FiatAsset("EUR", decimal.Decimal('0'))
  sold_at_profit_acquisitionfee = FiatAsset("EUR", decimal.Decimal('0'))
  sold_at_profit_otherfees = FiatAsset("EUR", decimal.Decimal('0'))
  sold_at_profit_sellingfee = FiatAsset("EUR", decimal.Decimal('0'))
  sold_at_loss = FiatAsset("EUR", decimal.Decimal('0'))
  sold_at_loss_sellingprice = FiatAsset("EUR", decimal.Decimal('0'))
  sold_at_loss_acquisitionprice = FiatAsset("EUR", decimal.Decimal('0'))
  sold_at_loss_acquisitionfee = FiatAsset("EUR", decimal.Decimal('0'))
  sold_at_loss_otherfees = FiatAsset("EUR", decimal.Decimal('0'))
  sold_at_loss_sellingfee = FiatAsset("EUR", decimal.Decimal('0'))
  rewards = FiatAsset("EUR", decimal.Decimal('0'))
  futuresProfit = FiatAsset("EUR", decimal.Decimal('0'))
  futuresLoss = FiatAsset("EUR", decimal.Decimal('0'))
  batch_amounts = {}
  asset_batch_counts = {}
  batch_names = {}
  reports: list[TaxReport] = []
  for tax_event in tax_events:
    batch_name = get_batch_name(tax_event.asset.asset, tax_event.asset.batch_id, asset_batch_counts, batch_names)
    batch_amount = batch_amounts.setdefault(batch_name, decimal.Decimal(0))
    crypto_amount = tax_event.asset.asset.value if tax_event.asset.asset.type != AssetType.NFT else decimal.Decimal(1)
    if False:
      pass
    if tax_event.type in [TaxEventType.SellCryptoWithAssumedCost20Percent, 
                          TaxEventType.SellCryptoWithAssumedCost40Percent]:
      if tax_event.realized_profit_or_loss.value < decimal.Decimal('0'):
        raise Exception("Cannot be negative with assumed cost")
        # sold_at_loss += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.realized_profit_or_loss)
      else:
        if report_begin_date <= tax_event.UTC_Time < report_end_date:
          sold_at_profit += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.realized_profit_or_loss).as_approximate()
          sold_at_profit_acquisitionprice += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.assumed_cost_basis).as_approximate()
          sold_at_profit_sellingprice += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.fiat_revenue).as_approximate()

        batch_amounts[batch_name] = batch_amount - crypto_amount
        reports.append(TaxReport(
          type=TaxReportEventType.Sell,
          batch_name=batch_name,
          Acquisition_UTC_Time=tax_event.asset.timeline[0].UTC_Time,
          Sale_UTC_Time=tax_event.UTC_Time,
          crypto_key=tax_event.asset.asset.get_simple_key(),
          crypto_amount=crypto_amount,
          buy_cost=tax_event.cost_basis,
          buy_fee=tax_event.buy_fee,
          sell_revenue=tax_event.fiat_revenue,
          sell_fee=tax_event.sell_fee,
          other_fees=tax_event.collected_fees,
          assumed_cost=tax_event.assumed_cost_basis,
          platform=tax_event.asset.timeline[-1].platform,
          wallet_id=tax_event.asset.timeline[-1].from_wallet,
          realized_profit_and_loss=tax_event.realized_profit_or_loss,
          profit_and_loss_type=TaxProfitAndLossType.SellProfit,
          story=tax_event.asset.story(report_language),
        ))
    elif tax_event.type in [
        TaxEventType.SellCryptoWithRealCostAndFees,
      ]:
      if tax_event.realized_profit_or_loss.value < decimal.Decimal('0'):
        if report_begin_date <= tax_event.UTC_Time < report_end_date:
          sold_at_loss += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.realized_profit_or_loss)
          sold_at_loss_acquisitionprice += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.cost_basis)
          sold_at_loss_acquisitionfee += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.buy_fee)
          sold_at_loss_sellingprice += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.fiat_revenue)
          sold_at_loss_otherfees += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.collected_fees)
          sold_at_loss_sellingfee += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.sell_fee)
        
        batch_amounts[batch_name] = batch_amount - crypto_amount
        reports.append(TaxReport(
          type=TaxReportEventType.Sell,
          batch_name=batch_name,
          Acquisition_UTC_Time=tax_event.asset.timeline[0].UTC_Time,
          Sale_UTC_Time=tax_event.UTC_Time,
          crypto_key=tax_event.asset.asset.get_simple_key(),
          crypto_amount=crypto_amount,
          buy_cost=tax_event.cost_basis,
          buy_fee=tax_event.buy_fee,
          sell_revenue=tax_event.fiat_revenue,
          sell_fee=tax_event.sell_fee,
          other_fees=tax_event.collected_fees,
          assumed_cost=tax_event.assumed_cost_basis,
          platform=tax_event.asset.timeline[-1].platform,
          wallet_id=tax_event.asset.timeline[-1].from_wallet,
          realized_profit_and_loss=tax_event.realized_profit_or_loss,
          profit_and_loss_type=TaxProfitAndLossType.SellLoss,
          story=tax_event.asset.story(report_language),
        ))
      else:
        if report_begin_date <= tax_event.UTC_Time < report_end_date:
          sold_at_profit += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.realized_profit_or_loss)
          sold_at_profit_acquisitionprice += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.cost_basis)
          sold_at_profit_acquisitionfee += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.buy_fee)
          sold_at_profit_sellingprice += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.fiat_revenue)
          sold_at_profit_otherfees += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.collected_fees)
          sold_at_profit_sellingfee += get_EUR_price_for_asset(tax_event.UTC_Time, tax_event.sell_fee)

        batch_amounts[batch_name] = batch_amount - crypto_amount
        reports.append(TaxReport(
          type=TaxReportEventType.Sell,
          batch_name=batch_name,
          Acquisition_UTC_Time=tax_event.asset.timeline[0].UTC_Time,
          Sale_UTC_Time=tax_event.UTC_Time,
          crypto_key=tax_event.asset.asset.get_simple_key(),
          crypto_amount=crypto_amount,
          buy_cost=tax_event.cost_basis,
          buy_fee=tax_event.buy_fee,
          sell_revenue=tax_event.fiat_revenue,
          sell_fee=tax_event.sell_fee,
          other_fees=tax_event.collected_fees,
          assumed_cost=tax_event.assumed_cost_basis,
          platform=tax_event.asset.timeline[-1].platform,
          wallet_id=tax_event.asset.timeline[-1].from_wallet,
          realized_profit_and_loss=tax_event.realized_profit_or_loss,
          profit_and_loss_type=TaxProfitAndLossType.SellProfit,
          story=tax_event.asset.story(report_language),
        ))
    elif tax_event.type == TaxEventType.CryptoReward:
      batch_amounts[batch_name] = batch_amount + crypto_amount
      reports.append(TaxReport(
        type=TaxReportEventType.Buy,
        batch_name=batch_name,
        Acquisition_UTC_Time=tax_event.UTC_Time,
        crypto_key=tax_event.asset.asset.get_simple_key(),
        crypto_amount=crypto_amount,
        platform=tax_event.asset.timeline[0].platform,
        wallet_id=tax_event.asset.timeline[0].to_wallet,
        buy_cost=tax_event.asset.timeline[0].net_worth,
        buy_fee=None,
        realized_profit_and_loss=tax_event.asset.timeline[0].net_worth,
        profit_and_loss_type=TaxProfitAndLossType.Reward,
        story=tax_event.asset.timeline[0].story(report_language),
      ))
      if report_begin_date <= tax_event.UTC_Time < report_end_date:
        rewards += get_EUR_price_for_coin(tax_event.UTC_Time, tax_event.realized_profit_or_loss.coin, tax_event.realized_profit_or_loss.value)
    elif tax_event.type == TaxEventType.FuturesRealizedProfit:
      batch_amounts[batch_name] = batch_amount + crypto_amount
      reports.append(TaxReport(
        type=TaxReportEventType.Buy,
        batch_name=batch_name,
        Acquisition_UTC_Time=tax_event.UTC_Time,
        crypto_key=tax_event.asset.asset.get_simple_key(),
        crypto_amount=crypto_amount,
        platform=tax_event.asset.timeline[0].platform,
        wallet_id=tax_event.asset.timeline[0].to_wallet,
        buy_cost=tax_event.asset.timeline[0].net_worth,
        buy_fee=None,
        realized_profit_and_loss=tax_event.asset.timeline[0].net_worth,
        profit_and_loss_type=TaxProfitAndLossType.FuturesProfit,
        story=tax_event.asset.timeline[0].story(report_language),
      ))
      if report_begin_date <= tax_event.UTC_Time < report_end_date:
        futuresProfit += get_EUR_price_for_coin(tax_event.UTC_Time, tax_event.realized_profit_or_loss.coin, tax_event.realized_profit_or_loss.value)
    elif tax_event.type in [TaxEventType.FuturesFee, TaxEventType.FuturesRealizedLoss]:
      reports.append(TaxReport(
        type=TaxReportEventType.Sell,
        batch_name=batch_name,
        Acquisition_UTC_Time=tax_event.asset.timeline[0].UTC_Time,
        Sale_UTC_Time=tax_event.UTC_Time,
        crypto_key=tax_event.asset.asset.get_simple_key(),
        crypto_amount=crypto_amount,
        platform=tax_event.asset.timeline[-1].platform,
        wallet_id=tax_event.asset.timeline[-1].from_wallet,
        realized_profit_and_loss=tax_event.realized_profit_or_loss,
        profit_and_loss_type=TaxProfitAndLossType.FuturesLoss,
        story=tax_event.asset.timeline[-1].story(report_language),
      ))
      if report_begin_date <= tax_event.UTC_Time < report_end_date:
        futuresLoss += get_EUR_price_for_coin(tax_event.UTC_Time, tax_event.realized_profit_or_loss.coin, tax_event.realized_profit_or_loss.value)
    elif tax_event.type in [TaxEventType.BuyCrypto]:
      batch_amounts[batch_name] = batch_amount + crypto_amount
      reports.append(TaxReport(
        type=TaxReportEventType.Buy,
        batch_name=batch_name,
        Acquisition_UTC_Time=tax_event.UTC_Time,
        crypto_key=tax_event.asset.asset.get_simple_key(),
        crypto_amount=crypto_amount,
        platform=tax_event.asset.timeline[0].platform,
        wallet_id=tax_event.asset.timeline[0].to_wallet,
        buy_cost=tax_event.asset.timeline[0].cost,
        buy_fee=tax_event.asset.timeline[0].fee,
        profit_and_loss_type=TaxProfitAndLossType.NA,
        story=tax_event.asset.timeline[0].story(report_language),
      ))
      pass
    else:
      raise Exception(f"Not implemented tax event type: {tax_event.type}")
  
  with open(f"{os.path.splitext(TAX_REPORT_FILE)[0]}_totals.txt", "w", encoding="utf-8") as totals_file:
    print(f"Spot&wallets profit: {sold_at_profit.to_report_str()}", file=totals_file)
    print(f"Spot&wallets loss: {sold_at_loss.to_report_str()}", file=totals_file)
    print(f"Spot&wallets total: {(sold_at_profit+sold_at_loss).to_report_str()}", file=totals_file)
    print(file=totals_file)
    print(f"Rewards total: {(rewards).to_report_str()}", file=totals_file)
    print(file=totals_file)
    print(f"futures profit: {futuresProfit.to_report_str()}", file=totals_file)
    print(f"futures loss: {futuresLoss.to_report_str()}", file=totals_file)
    print(file=totals_file)
    print(f"Tax total (30%) = (profit + loss + rewards + futures profit) * 0.30 = {((sold_at_profit + sold_at_loss + rewards + futuresProfit) * decimal.Decimal('0.30')).as_approximate().to_report_str()}", file=totals_file)

    print(file=totals_file)
    print(f"{sold_at_profit=}", file=totals_file)
    print(f"{sold_at_profit_sellingprice=}", file=totals_file)
    print(f"{sold_at_profit_acquisitionprice=}", file=totals_file)
    print(f"{sold_at_profit_acquisitionfee=}", file=totals_file)
    print(f"{sold_at_profit_otherfees=}", file=totals_file)
    print(f"{sold_at_profit_sellingfee=}", file=totals_file)
    print(file=totals_file)
    print(f"{sold_at_loss=}", file=totals_file)
    print(f"{sold_at_loss_sellingprice=}", file=totals_file)
    print(f"{sold_at_loss_acquisitionprice=}", file=totals_file)
    print(f"{sold_at_loss_acquisitionfee=}", file=totals_file)
    print(f"{sold_at_loss_otherfees=}", file=totals_file)
    print(f"{sold_at_loss_sellingfee=}", file=totals_file)
    print(file=totals_file)
    print(f"{rewards=}", file=totals_file)
    print(file=totals_file)
    print(f"{futuresProfit=}", file=totals_file)
    print(f"{futuresLoss=}", file=totals_file)

  if len(reports) != 0:
    with open(TAX_REPORT_FILE, "w", encoding="utf-8", newline="") as tax_report_file:
      csv_writer = csv.DictWriter(tax_report_file, fieldnames=list(reports[0].to_json_dict_by_language(report_language).keys()))
      csv_writer.writeheader()
      for report in reports:
        if report.type == TaxReportEventType.Buy and report.Acquisition_UTC_Time < report_begin_date:
          continue
        elif report.type == TaxReportEventType.Buy and report.Acquisition_UTC_Time >= report_end_date:
          continue
        elif report.type == TaxReportEventType.Sell and report.Sale_UTC_Time < report_begin_date:
          continue
        elif report.type == TaxReportEventType.Sell and report.Sale_UTC_Time >= report_end_date:
          continue
        csv_writer.writerow(report.to_json_dict_by_language(report_language))

  # for checking the amounts match to wallet totals
  # amounts = {}
  # for k in batch_amounts:
  #   if batch_amounts[k] < 0:
  #     raise Exception()
  #   if batch_amounts[k] > 0:
  #     key = k.split("_")[0]
  #     a = amounts.setdefault(key, decimal.Decimal(0))
  #     amounts[key] = a + batch_amounts[k]
  
  # for k in sorted(amounts.keys()):
  #   print(k, amounts[k])

class TaxReportEventType:
  Buy="buy"
  Sell="sell"

class TaxProfitAndLossType:
  NA="N/A"
  SellProfit="sell_profit"
  SellLoss="sell_loss"
  Reward="reward"
  FuturesProfit="futures_profit"
  FuturesLoss="futures_loss"

@dataclasses.dataclass(kw_only=True)
class TaxReport:
  type: str
  batch_name: str
  Acquisition_UTC_Time: datetime.datetime
  Sale_UTC_Time: None | datetime.datetime = None
  crypto_key: str
  crypto_amount: decimal.Decimal
  platform: str
  wallet_id: str
  buy_cost: None | FiatAsset = None
  buy_fee: None | FiatAsset = None
  story: str
  other_fees: None | FiatAsset = None
  sell_revenue: None | FiatAsset = None
  sell_fee: None | FiatAsset = None
  assumed_cost: None | FiatAsset = None
  realized_profit_and_loss: None | FiatAsset = None
  profit_and_loss_type: str

  def __post_init__(self):
    self.buy_cost = self.check_EUR(self.buy_cost)
    self.buy_fee = self.check_EUR(self.buy_fee)
    self.other_fees = self.check_EUR(self.other_fees)
    self.sell_revenue = self.check_EUR(self.sell_revenue)
    self.sell_fee = self.check_EUR(self.sell_fee)
    self.assumed_cost = self.check_EUR(self.assumed_cost)
    self.realized_profit_and_loss = self.check_EUR(self.realized_profit_and_loss)
  
  def check_EUR(self, fiat):
    if fiat is None:
      return None
    elif fiat.coin != "EUR":
      raise Exception(f"Fiat asset not EUR: {str(fiat)}")
    return fiat
  
  def to_json_dict(self):
    return {
      "type": self.type,
      "batch_name": self.batch_name,
      "Acquisition_UTC_Time": self.Acquisition_UTC_Time.isoformat(" "),
      "Sale_UTC_Time": self.Sale_UTC_Time.isoformat(" ") if self.Sale_UTC_Time is not None else "",
      "crypto_key": self.crypto_key,
      "crypto_amount": str(self.crypto_amount),
      "platform": self.platform,
      "wallet_id": self.wallet_id,
      "buy_cost_EUR": str(self.buy_cost.value) if self.buy_cost is not None else "",
      "buy_fee_EUR": str(self.buy_fee.value) if self.buy_fee is not None else "",
      "other_fees_EUR": str(self.other_fees.value) if self.other_fees is not None else "",
      "sell_revenue_EUR": str(self.sell_revenue.value) if self.sell_revenue is not None else "",
      "sell_fee_EUR": str(self.sell_fee.value) if self.sell_fee is not None else "",
      "assumed_cost_EUR": str(self.assumed_cost.value) if self.assumed_cost is not None else "",
      "realized_profit_and_loss_EUR": str(self.realized_profit_and_loss.value) if self.realized_profit_and_loss is not None else "",
      "profit_and_loss_type": self.profit_and_loss_type,
      "story": self.story,
    }
  
  def to_json_dict_by_language(self, language = "en"):
    report_dict = self.to_json_dict()
    if language == "en":
      return report_dict
    if language == "fi":
      translations = {
        TaxReportEventType.Buy: "Osto",
        TaxReportEventType.Sell: "Myynti",
        TaxProfitAndLossType.NA: "N/A",
        TaxProfitAndLossType.FuturesLoss: "Futuuri, tappio",
        TaxProfitAndLossType.FuturesProfit: "Futuuri, voitto",
        TaxProfitAndLossType.Reward: "Palkkio",
        TaxProfitAndLossType.SellProfit: "Myynti, voitto",
        TaxProfitAndLossType.SellLoss: "Myynti, tappio",
      }
      return {
        "tyyppi": translations[report_dict["type"]],
        "erätunnus": report_dict["batch_name"],
        "hankittu (UTC)": report_dict["Acquisition_UTC_Time"],
        "myyty/realisoitu (UTC)": report_dict["Sale_UTC_Time"],
        "virtuaalivaluutta": report_dict["crypto_key"],
        "määrä": report_dict["crypto_amount"],
        "alusta": report_dict["platform"],
        "salkku/lompakko": report_dict["wallet_id"],
        "hankintahinta EUR": report_dict["buy_cost_EUR"],
        "ostokulut EUR": report_dict["buy_fee_EUR"],
        "muut kulut EUR": report_dict["other_fees_EUR"],
        "myyntihinta EUR": report_dict["sell_revenue_EUR"],
        "myyntikulut EUR": report_dict["sell_fee_EUR"],
        "hankintameno-olettama EUR": report_dict["assumed_cost_EUR"],
        "luovutusvoitto tai -tappio EUR": report_dict["realized_profit_and_loss_EUR"],
        "voitto-/tappiotyyppi": translations[report_dict["profit_and_loss_type"]],
        "virtuaalivaluuttaerän historia": report_dict["story"],
      }
