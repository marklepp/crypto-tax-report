import typing
import datetime
import urllib.request
import urllib.error
import pathlib
import os
import shutil
import hashlib
import csv
import dataclasses
import decimal
import bisect
import math

from libs.generic_transactions import Asset, AssetType, CryptoAsset, FiatAsset
from libs.utils import unzip_to_directory

# TODO: Switch to USDC as the main comparison currency
HISTORY_PRICE_DATA_DIRECTORY = os.path.normpath("./binance-price-history-data")
USDT_USD_HISTORY_PRICE_FILE = os.path.normpath("./common-price-data/usdt-usd-max.csv")

if not os.path.exists(USDT_USD_HISTORY_PRICE_FILE):
  raise Exception(f"Missing USDT/USD history price file: \"{USDT_USD_HISTORY_PRICE_FILE}\"")

class KlineHistoryCsvKeys:
  OpenTime = "Open time"
  Open = "Open"
  High = "High"
  Low = "Low"
  Close = "Close"
  Volume = "Volume"
  CloseTime = "Close time"
  QuoteAssetVolume = "Quote asset volume"
  NumberOfTrades = "Number of trades"
  TakerBuyBaseAssetVolume = "Taker buy base asset volume"
  TakerBuyQuoteAssetVolume = "Taker buy quote asset volume"
  Ignore = "Ignore"

# Order of the keys matters here
KLINE_HISTORY_CSV_KEYS = [
  KlineHistoryCsvKeys.OpenTime,
  KlineHistoryCsvKeys.Open,
  KlineHistoryCsvKeys.High,
  KlineHistoryCsvKeys.Low,
  KlineHistoryCsvKeys.Close,
  KlineHistoryCsvKeys.Volume,
  KlineHistoryCsvKeys.CloseTime,
  KlineHistoryCsvKeys.QuoteAssetVolume,
  KlineHistoryCsvKeys.NumberOfTrades,
  KlineHistoryCsvKeys.TakerBuyBaseAssetVolume,
  KlineHistoryCsvKeys.TakerBuyQuoteAssetVolume,
  KlineHistoryCsvKeys.Ignore,
]

class USDTUSD_HistoryKeys:
  Time = "snapped_at"
  Price = "price"
  MarketCap = "market_cap"
  TotalVolume = "total_volume"

class PriceHistoryKey:
  Time = "time"
  Price = "price"

class BinanceCandlePrecision:
  Seconds1 = "1s"
  Minutes1 = "1m"
  Minutes3 = "3m"
  Minutes5 = "5m"
  Minutes15 = "15m"
  Minutes30 = "30m"
  Hours1 = "1h"
  Hours2 = "2h"
  Hours4 = "4h"
  Hours6 = "6h"
  Hours8 = "8h"
  Hours12 = "12h"
  Days1 = "1d"
  Days3 = "3d"
  Weeks1 = "1w"
  Months1 = "1mo"

BINANCE_DAILY_HISTORY_URL_BASE = "https://data.binance.vision/data/spot/daily/klines"
BINANCE_MONTHLY_HISTORY_URL_BASE = "https://data.binance.vision/data/spot/monthly/klines"

def get_daily_history_zip_url(base_url_or_path: str, utc_time: datetime.datetime, binance_trade_ticker_pair: str, candle_time: str = BinanceCandlePrecision.Minutes1):
  time = utc_time.astimezone(datetime.timezone.utc)
  year_str = datetime.datetime.strftime(time, "%Y")
  month_str = datetime.datetime.strftime(time, "%m")
  day_str = datetime.datetime.strftime(time, "%d")
  zip_url = f"{base_url_or_path}/{binance_trade_ticker_pair}/{candle_time}/{binance_trade_ticker_pair}-{candle_time}-{year_str}-{month_str}-{day_str}.zip"
  zip_checksum_url = f"{zip_url}.CHECKSUM"
  return zip_url, zip_checksum_url

def get_monthly_history_zip_url(base_url_or_path: str, utc_time: datetime.datetime, binance_trade_ticker_pair: str, candle_time: str = BinanceCandlePrecision.Minutes1):
  time = utc_time.astimezone(datetime.timezone.utc)
  year_str = datetime.datetime.strftime(time, "%Y")
  month_str = datetime.datetime.strftime(time, "%m")
  zip_url = f"{base_url_or_path}/{binance_trade_ticker_pair}/{candle_time}/{binance_trade_ticker_pair}-{candle_time}-{year_str}-{month_str}.zip"
  zip_checksum_url = f"{zip_url}.CHECKSUM"
  return zip_url, zip_checksum_url

def get_monthly_history_unzip_path(base_path: str, utc_time: datetime.datetime, binance_trade_ticker_pair: str, candle_time: str = BinanceCandlePrecision.Minutes1):
  time = utc_time.astimezone(datetime.timezone.utc)
  year_str = datetime.datetime.strftime(time, "%Y")
  month_str = datetime.datetime.strftime(time, "%m")
  csv_path = f"{base_path}/{binance_trade_ticker_pair}/{candle_time}/{binance_trade_ticker_pair}-{candle_time}-{year_str}-{month_str}.csv"
  return csv_path

def get_daily_history_unzip_path(base_path: str, utc_time: datetime.datetime, binance_trade_ticker_pair: str, candle_time: str = BinanceCandlePrecision.Minutes1):
  time = utc_time.astimezone(datetime.timezone.utc)
  year_str = datetime.datetime.strftime(time, "%Y")
  month_str = datetime.datetime.strftime(time, "%m")
  day_str = datetime.datetime.strftime(time, "%d")
  csv_path = f"{base_path}/{binance_trade_ticker_pair}/{candle_time}/{year_str}-{month_str}/{binance_trade_ticker_pair}-{candle_time}-{year_str}-{month_str}-{day_str}.csv"
  return csv_path

def calculate_sha256checksum_for_file(filepath):
  checksum = ""
  with open(filepath, "rb") as file:
    checksum = hashlib.sha256(file.read()).hexdigest()
  return checksum

def check_against_sha256checksum_file(filepath, checksum_filepath):
  file_sha = calculate_sha256checksum_for_file(filepath)
  checksum_file_content = ""
  with open(checksum_filepath, "r") as file:
    checksum_file_content = file.read()
  checksum = checksum_file_content.split()[0] # usually in format "5678...e234  filename.ext"
  if file_sha != checksum:
    print(repr(file_sha), "!=", repr(checksum))
    return False
  return True

HTTP_FAILED_FETCHES = set()
INITED_HTTP_FAILS = False
FAILED_URLS_FILE = f"{HISTORY_PRICE_DATA_DIRECTORY}/http_failed_urls.txt"

def download_file_from_url(file_url:str, write_path:str):
  global HTTP_FAILED_FETCHES
  global INITED_HTTP_FAILS
  global FAILED_URLS_FILE
  if not INITED_HTTP_FAILS:
    INITED_HTTP_FAILS = True
    pathlib.Path(HISTORY_PRICE_DATA_DIRECTORY).mkdir(parents=True, exist_ok=True)
    if os.path.exists(FAILED_URLS_FILE):
      with open(FAILED_URLS_FILE, "r", encoding="utf8") as f:
        for line in f.readlines():
          HTTP_FAILED_FETCHES.add(line.rstrip("\n\r"))

  if file_url in HTTP_FAILED_FETCHES:
    raise Exception(f"Could not download history file '{str(file_url)}'")

  print(f"Connecting '{str(file_url)}'...")
  try:
    with urllib.request.urlopen(file_url) as url_stream:
      print(f"Downloading '{str(file_url)}'...")
      with open(write_path, "wb") as save_file:
        shutil.copyfileobj(url_stream, save_file)
  except urllib.error.HTTPError as err:
    if err.code == 404:
      HTTP_FAILED_FETCHES.add(file_url)
      with open(FAILED_URLS_FILE, "a", encoding="utf8") as f:
        f.writelines([f"{file_url}\n"])
    raise err



def read_kline_candle_file(filepath:str):
  lines = []
  with open(filepath, "r", encoding="utf8") as csvfile:
    csvReader = csv.DictReader(csvfile, fieldnames=KLINE_HISTORY_CSV_KEYS)
    for line in csvReader:
      lines.append(line)
  return lines

def spread_monthly_candle_file(binance_ticker_pair: str, monthly_file: str, daily_directory_base_path: str):
  lines = read_kline_candle_file(monthly_file)
  lines.sort(key=lambda x: x[KlineHistoryCsvKeys.OpenTime])
  i = 0
  while i < len(lines):
    line = lines[i]
    time = datetime.datetime.fromtimestamp(int(line[KlineHistoryCsvKeys.OpenTime])//1000, datetime.timezone.utc)
    filepath = get_daily_history_unzip_path(daily_directory_base_path, time, binance_ticker_pair, BinanceCandlePrecision.Minutes1)
    pathlib.Path(os.path.dirname(filepath)).mkdir(parents=True, exist_ok=True)
    with open(filepath, "w", encoding="utf8", newline='') as daily_file:
      csvwriter = csv.DictWriter(daily_file, fieldnames=KLINE_HISTORY_CSV_KEYS, extrasaction='ignore')
      while i < len(lines) and filepath == get_daily_history_unzip_path(daily_directory_base_path, time, binance_ticker_pair, BinanceCandlePrecision.Minutes1):
        csvwriter.writerow(line)
        i += 1
        if i < len(lines):
          line = lines[i]
          time = datetime.datetime.fromtimestamp(int(line[KlineHistoryCsvKeys.OpenTime])//1000, datetime.timezone.utc)
  

def read_open_prices_from_kline_candle_file(filepath:str):
  # print(f"reading '{filepath}'")
  open_prices = {}
  for k in [PriceHistoryKey.Time, PriceHistoryKey.Price]:
    open_prices[k] = []
  with open(filepath, "r", encoding="utf8") as csvfile:
    csvReader = csv.DictReader(csvfile, fieldnames=KLINE_HISTORY_CSV_KEYS)
    for line in csvReader:
      open_prices[PriceHistoryKey.Time].append(datetime.datetime.fromtimestamp(int(line[KlineHistoryCsvKeys.OpenTime])//1000, datetime.timezone.utc))
      open_prices[PriceHistoryKey.Price].append(decimal.Decimal(line[KlineHistoryCsvKeys.Open]))
  return open_prices

def read_daily_prices_from_usdt_usd_file(filepath:str):
  prices = {}
  for k in [PriceHistoryKey.Time, PriceHistoryKey.Price]:
    prices[k] = []
  with open(filepath, "r", encoding="utf8") as csvfile:
    csvReader = csv.DictReader(csvfile)
    for line in csvReader:
      prices[PriceHistoryKey.Time].append(datetime.datetime.fromisoformat(line[USDTUSD_HistoryKeys.Time].replace(" UTC","+00:00")).replace(tzinfo=datetime.timezone.utc))
      prices[PriceHistoryKey.Price].append(decimal.Decimal(line[USDTUSD_HistoryKeys.Price]))
  return prices



def download_monthly_history(utc_time: datetime.datetime, binance_trade_ticker_pair: str, candle_time: str = BinanceCandlePrecision.Minutes1):
  save_path, checksum_save_path = get_monthly_history_zip_url(f"{HISTORY_PRICE_DATA_DIRECTORY}/zips/monthly", utc_time, binance_trade_ticker_pair, candle_time)
  pathlib.Path(os.path.dirname(save_path)).mkdir(parents=True, exist_ok=True)

  try:
    if not (os.path.exists(save_path) and os.path.exists(checksum_save_path)):
      download_url, checksum_download_url = get_monthly_history_zip_url(BINANCE_MONTHLY_HISTORY_URL_BASE, utc_time, binance_trade_ticker_pair, candle_time)
      download_file_from_url(download_url, save_path)
      download_file_from_url(checksum_download_url, checksum_save_path)
  except Exception as err:
    # print(err)
    if os.path.exists(save_path):
      os.remove(save_path)
    if os.path.exists(checksum_save_path):
      os.remove(checksum_save_path)
    raise err

  success = check_against_sha256checksum_file(save_path, checksum_save_path)
  if not success:
    raise Exception(f"Checksums don't match: file '{save_path}' is corrupted!")
  
  csv_path = get_monthly_history_unzip_path(f"{HISTORY_PRICE_DATA_DIRECTORY}/monthly", utc_time, binance_trade_ticker_pair, candle_time)

  try:
    if not os.path.exists(csv_path):
      print(f"Unzipping '{save_path}'...")
      unzip_to_directory(save_path, os.path.dirname(csv_path))
      print(f"Spreading to daily files '{csv_path}")
      spread_monthly_candle_file(binance_trade_ticker_pair, csv_path, f"{HISTORY_PRICE_DATA_DIRECTORY}/daily")
  except Exception as err:
    # print(err)
    if os.path.exists(csv_path):
      os.remove(csv_path)
    raise err
  
  daily_csv_path = get_daily_history_unzip_path(f"{HISTORY_PRICE_DATA_DIRECTORY}/daily", utc_time, binance_trade_ticker_pair, candle_time)

  try:
    if not os.path.exists(daily_csv_path):
      raise Exception("No such file")
  except Exception as err:
    # print(err)
    if os.path.exists(daily_csv_path):
      os.remove(daily_csv_path)
    raise err
  
  return daily_csv_path

CACHED_DAYS_MAX_SIZE = 1000
CACHED_DAYS_RECENCY_LIST = []
CACHED_DAYS = {}
FETCH_SUCCESS_BY_CACHE_KEY = {}
FETCH_SUCCESS = "success"
FETCH_FAILURE = "fail"

class PriceHistoryType:
  EurUsdt = "eurusdt"
  UsdtUsd = "usdtusd"
  AgainstBTC = "_against_btc"
  AgainstUsdt = "_against_usdt"

def add_prices_to_cache(prices: dict[str, list], cache_key: str):
  global CACHED_DAYS
  global CACHED_DAYS_RECENCY_LIST
  global CACHED_DAYS_MAX_SIZE
  global USDT_USD_HISTORY_PRICE_FILE
  prices['CacheKey'] = cache_key
  CACHED_DAYS[cache_key] = prices
  CACHED_DAYS_RECENCY_LIST.append(prices)
  if len(CACHED_DAYS_RECENCY_LIST) > 100:
    p_to_pop = CACHED_DAYS_RECENCY_LIST[0]
    CACHED_DAYS.pop(p_to_pop['CacheKey'])
    CACHED_DAYS_RECENCY_LIST = CACHED_DAYS_RECENCY_LIST[1:]

def get_EUR_price_for_usdt(utc_time: datetime.datetime, usdt_amount: decimal.Decimal):
  global CACHED_DAYS
  time = utc_time.astimezone(datetime.timezone.utc)
  day_key = datetime.datetime.strftime(time, "%Y-%m-%d")
  binance_ticker = "EURUSDT"
  cache_key = binance_ticker + "-" + day_key

  prices = {"CacheKey": cache_key, PriceHistoryKey.Time: [], PriceHistoryKey.Price: []}

  if cache_key in CACHED_DAYS:
    prices = CACHED_DAYS[cache_key]
  else:
    csv_path = download_monthly_history(utc_time, binance_ticker)
    prices = read_open_prices_from_kline_candle_file(csv_path)
    add_prices_to_cache(prices, cache_key)

  idx = bisect.bisect_right(prices[PriceHistoryKey.Time], utc_time) - 1
  pair_price = prices[PriceHistoryKey.Price][idx]
  eur_amount = usdt_amount / pair_price
  return FiatAsset.from_approximate_value("EUR", eur_amount)

def get_EUR_price_for_usd(utc_time: datetime.datetime, usd_amount: decimal.Decimal):
  global CACHED_DAYS
  global USDT_USD_HISTORY_PRICE_FILE
  cache_key = "USDTUSD"
  
  prices = {"CacheKey": cache_key, PriceHistoryKey.Time: [], PriceHistoryKey.Price: []}
  if cache_key in CACHED_DAYS:
    prices = CACHED_DAYS[cache_key]
  else:
    prices = read_daily_prices_from_usdt_usd_file(USDT_USD_HISTORY_PRICE_FILE)
    add_prices_to_cache(prices, cache_key)

  idx = bisect.bisect_right(prices[PriceHistoryKey.Time], utc_time) - 1
  usdt_usd_pair_price = prices[PriceHistoryKey.Price][idx]
  usdt_amount = usd_amount / usdt_usd_pair_price
  return get_EUR_price_for_coin(utc_time, "USDT", usdt_amount)

def try_fetch_pair(utc_time: datetime.datetime, binance_pair_ticker: str, cache_key: str):
  global CACHED_DAYS
  global FETCH_SUCCESS_BY_CACHE_KEY
  if cache_key in CACHED_DAYS:
    return FETCH_SUCCESS, CACHED_DAYS[cache_key]
  
  if FETCH_SUCCESS_BY_CACHE_KEY.get(cache_key, FETCH_SUCCESS) == FETCH_FAILURE:
    return FETCH_FAILURE, None
  
  try:
    csv_path = download_monthly_history(utc_time, binance_pair_ticker)
    prices = read_open_prices_from_kline_candle_file(csv_path)
    add_prices_to_cache(prices, cache_key)
    FETCH_SUCCESS_BY_CACHE_KEY[cache_key] = FETCH_SUCCESS
    return FETCH_SUCCESS, prices
  except Exception as err:
    FETCH_SUCCESS_BY_CACHE_KEY[cache_key] = FETCH_FAILURE
    return FETCH_FAILURE, None


def get_EUR_price_for_crypto(utc_time: datetime.datetime, coin_binance_ticker: str, amount: decimal.Decimal):
  global CACHED_DAYS
  global FETCH_SUCCESS_BY_CACHE_KEY
  time = utc_time.astimezone(datetime.timezone.utc)
  day_key = datetime.datetime.strftime(time, "%Y-%m-%d")
  against_usdt_ticker = f"{coin_binance_ticker}USDT"
  cache_key = against_usdt_ticker + "-" + day_key

  # Try to fetch from cache, then the most common ticker pairs.
  #   the most common pairs in binance are against USDT, BTC, ETH and BNB.
  #   This might have changed after EU MiCA regulations, as USDT is banned to be listed in the EU.
  # TODO: Switch to USDC as the main compare currency.
  prices = {"CacheKey": cache_key, PriceHistoryKey.Time: [], PriceHistoryKey.Price: []}
  status, prices = try_fetch_pair(utc_time, against_usdt_ticker, cache_key)
  if status == FETCH_SUCCESS:
    idx = bisect.bisect_right(prices[PriceHistoryKey.Time], utc_time) - 1
    pair_price = prices[PriceHistoryKey.Price][idx]
    usdt_amount = amount * pair_price
    return get_EUR_price_for_coin(utc_time, "USDT", usdt_amount)
  
  against_btc_ticker = f"{coin_binance_ticker}BTC"
  cache_key = against_btc_ticker + "-" + day_key
  status, prices = try_fetch_pair(utc_time, against_btc_ticker, cache_key)
  if status == FETCH_SUCCESS:
    idx = bisect.bisect_right(prices[PriceHistoryKey.Time], utc_time) - 1
    pair_price = prices[PriceHistoryKey.Price][idx]
    btc_amount = amount * pair_price
    return get_EUR_price_for_coin(utc_time, "BTC", btc_amount)

  against_eth_ticker = f"{coin_binance_ticker}ETH"
  cache_key = against_eth_ticker + "-" + day_key
  status, prices = try_fetch_pair(utc_time, against_eth_ticker, cache_key)
  if status == FETCH_SUCCESS:
    idx = bisect.bisect_right(prices[PriceHistoryKey.Time], utc_time) - 1
    pair_price = prices[PriceHistoryKey.Price][idx]
    eth_amount = amount * pair_price
    return get_EUR_price_for_coin(utc_time, "ETH", eth_amount)
  
  against_bnb_ticker = f"{coin_binance_ticker}BNB"
  cache_key = against_bnb_ticker + "-" + day_key
  status, prices = try_fetch_pair(utc_time, against_bnb_ticker, cache_key)
  if status == FETCH_SUCCESS:
    idx = bisect.bisect_right(prices[PriceHistoryKey.Time], utc_time) - 1
    pair_price = prices[PriceHistoryKey.Price][idx]
    bnb_amount = amount * pair_price
    return get_EUR_price_for_coin(utc_time, "BNB", bnb_amount)
  
  # TODO: Fix: legacy workaround for a couple of tokens
  if coin_binance_ticker == "LUNC":
    return get_EUR_price_for_crypto(utc_time, "LUNA", amount)
  if coin_binance_ticker == "USTC":
    return get_EUR_price_for_crypto(utc_time, "UST", amount)
  if coin_binance_ticker == "WBNB":
    return get_EUR_price_for_crypto(utc_time, "BNB", amount)
  if coin_binance_ticker == "WETH":
    return get_EUR_price_for_crypto(utc_time, "ETH", amount)
  if coin_binance_ticker.upper() != coin_binance_ticker:
    return get_EUR_price_for_crypto(utc_time, coin_binance_ticker.upper(), amount)

  with open(f"{HISTORY_PRICE_DATA_DIRECTORY}/failed_price_paths.txt", "a", encoding="utf8") as f:
    f.writelines([f"Could not find a price path for token '{coin_binance_ticker}' at {utc_time}\n"])
  
  return None


def get_EUR_price_for_coin(utc_time: datetime.datetime, coin_binance_ticker: str, amount: decimal.Decimal):
  time = utc_time.astimezone(datetime.timezone.utc)
  if coin_binance_ticker == "EUR":
    return FiatAsset("EUR", amount)
  if coin_binance_ticker == "USD":
    return get_EUR_price_for_usd(time, amount)
  if coin_binance_ticker == "USDT":
    return get_EUR_price_for_usdt(time, amount)
  return get_EUR_price_for_crypto(time, coin_binance_ticker, amount)

TOKEN_TO_BINANCE = {
  "0x62d0a8458ed7719fdaf978fe5929c6d342b0bfce": "BEAMX",
  "0x949d48eca67b17269629c7194f4b727d4ef9e5d6": "MC",
}

ASSET_NAME_UNTIL_DATE_IN_BINANCE = {
  "LUNC": ["LUNA", datetime.datetime.fromisoformat("2022-05-31T00:00+00:00")], # this is a guessed date
  "USTC": ["UST", datetime.datetime.fromisoformat("2022-05-31T00:00+00:00")], # this is a guessed date
}

def get_EUR_price_for_asset(utc_time: datetime.datetime, asset: Asset):
  if asset.type == AssetType.Fiat:
    return get_EUR_price_for_coin(utc_time, asset.coin, asset.value)
  if asset.type == AssetType.Crypto:
    if asset.contract_address in TOKEN_TO_BINANCE:
      return get_EUR_price_for_coin(utc_time, TOKEN_TO_BINANCE[asset.contract_address], asset.value)
    if asset.coin.upper() in ASSET_NAME_UNTIL_DATE_IN_BINANCE:
      old_name, change_date = ASSET_NAME_UNTIL_DATE_IN_BINANCE[asset.coin.upper()]
      if utc_time <= change_date:
        copied = CryptoAsset.from_json_obj(asset.to_json_obj())
        copied.coin = old_name
        return get_EUR_price_for_asset(utc_time, copied)
    return get_EUR_price_for_coin(utc_time, asset.coin, asset.value)
  else:
    raise Exception("Not implemented: " + str(asset))


def get_asset_price_at_tx(utc_time:datetime.datetime, asset_at_tx, asset_worth_at_tx):
  asset_worth_at_tx = get_EUR_price_for_coin(utc_time, asset_worth_at_tx.coin, asset_worth_at_tx.value)
  fiat_price = FiatAsset("EUR", decimal.Decimal('0'))
  if asset_at_tx.type == AssetType.Fiat:
    if asset_at_tx.value != decimal.Decimal('0'):
      fiat_price = FiatAsset(asset_worth_at_tx.coin, asset_worth_at_tx.value / asset_at_tx.value)
  elif asset_at_tx.type == AssetType.Crypto:
    if asset_at_tx.value != decimal.Decimal('0'):
      fiat_price = FiatAsset(asset_worth_at_tx.coin, asset_worth_at_tx.value / asset_at_tx.value)
  elif asset_at_tx.type == AssetType.NFT:
    return asset_worth_at_tx
  else:
    raise Exception("Not implemented")
  return fiat_price


class PriceHistory:
  def __init__(self):
    self._latest_prices_by_token = {}
    pass

  def register_price(self, utc_time: datetime.datetime, asset: Asset, asset_net_worth: FiatAsset):
    if asset_net_worth is None:
      return
    key = asset.get_simple_key()
    worth_per_token = get_asset_price_at_tx(utc_time, asset, asset_net_worth)
    worth_in_eur = get_EUR_price_for_coin(utc_time, worth_per_token.coin, worth_per_token.value)
    latest = self._latest_prices_by_token.setdefault(key, {"time": utc_time, "price_per_token": worth_in_eur})
    if latest['time'] < utc_time:
      latest['time'] = utc_time
      latest['price_per_token'] = worth_in_eur

  def get_net_worth_by_latest_registered_price(self, asset):
    latest = self._latest_prices_by_token.get(asset.get_simple_key(), None)
    if latest is None:
      return None
    if asset.type == AssetType.Fiat:
      return (latest['price_per_token'] * asset.value).as_approximate()
    if asset.type == AssetType.Crypto:
      return (latest['price_per_token'] * asset.value).as_approximate()
    if asset.type == AssetType.NFT:
      return latest['price_per_token']
    raise Exception("Not implemented: " + str(asset))

  
def test_monthly_download():
  for year in ["2021", "2022", "2023"]:
    for month in range(1,13):
      mo = str(month) if month > 9 else "0" + str(month)
      for day in range(1,29):
        d = str(day) if day > 9 else "0" + str(day)
        time = datetime.datetime.fromisoformat(f"{year}-{mo}-{d} 02:00:34+02:00")
        price = get_EUR_price_for_coin(time, "USDT", decimal.Decimal('1'))
        # for i in range(24):
        #   for j in range(60):
        #     h = str(i) if i > 9 else "0" + str(i)
        #     m = str(j) if j > 9 else "0" + str(j)
            # print(time, round(price*100)/100, "USDT/EUR")

def test_single_item_price():
  time = datetime.datetime.fromisoformat(f"2023-08-01 05:41:10+00:00")
  amount = decimal.Decimal('10.43')
  ticker = "USD"
  price = get_EUR_price_for_coin(time, ticker, amount)
  print(time,amount,ticker, "=", price,"EUR")

if __name__=="__main__":
  # test_monthly_download()
  test_single_item_price()