import csv
import datetime
import decimal
import enum
import typing
import dataclasses
from libs.generic_transactions import GLOBAL_FIAT_TICKERS, AssetType, CryptoAsset, CryptoPlatform, FiatAsset, Transaction, TransactionType, get_id
from libs.utils import isoformat_to_tz_aware, tz_aware_to_unknown_tz_isoformat
from libs.binance_price_history import get_EUR_price_for_asset, get_EUR_price_for_coin

BINANCE_LAUNCHPOOL_COIN_REWARD_BEFORE_LISTING = {
  "ALICE": {"listing_time": datetime.datetime.fromtimestamp(1615788000000//1000, tz=datetime.timezone.utc)},
  "TLM": {"listing_time": datetime.datetime.fromtimestamp(1618293600000//1000, tz=datetime.timezone.utc)},
}

BINANCE_TRANSACTION_EXPORT_DICT_KEYS = [
  "User_ID",
  "UTC_Time",
  "Account",
  "Operation",
  "Coin",
  "Change",
  "Remark"
]


def init_binance_export_typed_parts():
  parts = {
    "binance_convert": [],
    "bnb_small_assets_exchange_lines": [],
    "bnb_vault_rewards": [],
    "launchpad_subscription": [], # MANUAL FIX BY EACH launchpad_token_distribution
    "launchpool_subscription/redemption": [], # ignored for now, same amount in and out, rewards taxable
    "staking_purchase/redemption": [], # rewards taxable, in and out might differ if early redemption
    "simple_earn_flexible_subscription/redemption": [], # ignored for now, same amount in and out, rewards taxable
    "launchpool_earnings": [],
    "staking_rewards": [],
    "simple_earn_flexible": [],
    "simple_earn_locked": [],
    "cash_voucher_distribution": [],
    "cashback_voucher": [],
    "commission_rebate": [],
    "launchpad_token_distribution": [], # MANUAL FIX BY EACH launchpad_subscription
    "swap_farming_rewards": [],
    "binance_airdrop_assets": [],
    "binance_trade_v0": [],
    "binance_trade_v1": [],
    "binance_deposits_and_deposit_buys": [],
    "binance_deposit_buys_by_transaction_id": {},
    "binance_liquid_swap_staking_transactions": [],
    "binance_liquid_swap_staking_history": [],
    "binance_token_rebranding": [],
    "binance_fiat_buy_crypto": [],
    "binance_withdraws": [],
    "transfer_spot/futures": [],
    "transfer_spot/funding": [],
    "binance_card_spending": [],
    "binance_card_cashback": [],
    "funding_binance_convert": [],
    "funding_crypto_box": [],
    "futures_fees": [],
    "futures_asset_conversion": [],
    "futures_referrer_rebates": [],
    "futures_realized_profit_and_loss": [],
    "futures_option_purchase": [], # MANUAL FIX EACH
    "all_futures": [],
    "all_rest":[]
  }
  return parts


def extract_typed_parts_from_binance_transaction_export(parts, raw_data_csv_name):
  has_launchpad_buys = False
  has_option_buys = False
  with open(raw_data_csv_name, "r", encoding="utf8") as raw_data_file:
    for line in csv.DictReader(raw_data_file):
      line['UTC_Time'] = isoformat_to_tz_aware(line["UTC_Time"])
      if line['Coin'] in GLOBAL_FIAT_TICKERS:
        line['Asset'] = FiatAsset(line['Coin'], decimal.Decimal(line['Change']))
      else:
        line['Asset'] = CryptoAsset(line['Coin'], decimal.Decimal(line['Change']), CryptoPlatform.Binance)

      if False:
        pass
      elif line['Account'] == "USD-M Futures":
        if line['Operation'] == "Transfer Between Spot Account and UM Futures Account":
          parts['transfer_spot/futures'].append(line)
        elif line['Operation'] in ["Fee", "Funding Fee", "Insurance Fund Compensation"]:
          parts['futures_fees'].append(line)
        elif line['Operation'] in ["Realized Profit and Loss"]:
          parts['futures_realized_profit_and_loss'].append(line)
        elif line['Operation'] in ["Referrer Rebates", "Referrer Commission", "Referee Commission"]:
          parts['futures_referrer_rebates'].append(line)
        elif line['Operation'] in ["Asset Conversion Transfer", "Futures Convert"]:
          parts['futures_asset_conversion'].append(line)
        elif line['Operation'] in ["Option Purchase"]:
          has_option_buys = True
          parts['all_rest'].append(line)
          # parts['futures_option_purchase'].append(line)
        else:
          parts["all_rest"].append(line)
      elif line['Account'] == "Funding":
        if line['Operation'] == "Transfer Between Main and Funding Wallet":
          parts['transfer_spot/funding'].append(line)
        # newer binance report puts this in funding even though spot is affected
        elif line['Operation'] == "Launchpool Earnings Withdrawal":
          parts['launchpool_earnings'].append(line)
        elif line['Operation'] == "Binance Card Spending":
          parts['binance_card_spending'].append(line)
        elif line['Operation'] == "Binance Card Cashback":
          parts['binance_card_cashback'].append(line)
        elif line['Operation'] == "Binance Convert":
          parts['funding_binance_convert'].append(line)
        elif line['Operation'] == "Crypto Box":
          parts['funding_crypto_box'].append(line)
        else:
          parts["all_rest"].append(line)
      elif line['Account'] != "Spot":
        parts['all_rest'].append(line)
      elif line['Operation'] == "Transfer Between Main and Funding Wallet":
        parts['transfer_spot/funding'].append(line)
      elif line['Operation'] == "Transfer Between Spot Account and UM Futures Account":
        parts['transfer_spot/futures'].append(line)
      # staking purchase / redemption were changed to simple earn locked subscription / redemption
      # there might me matches of 'Staking Purchase' to 'Simple Earn Locked Redemption' after that change
      elif line['Operation'] in ["Staking Purchase", "Staking Redemption", "Simple Earn Locked Subscription", "Simple Earn Locked Redemption"]:
        parts['staking_purchase/redemption'].append(line)
      elif line['Operation'] in ["Launchpad Subscribe"]:
        has_launchpad_buys = True
        parts['all_rest'].append(line)
        # parts['launchpad_subscription'].append(line)
      elif line['Operation'] in ["Launchpool Subscription/Redemption"]:
        parts['launchpool_subscription/redemption'].append(line)
      elif line['Operation'] in ["Simple Earn Flexible Subscription", "Simple Earn Flexible Redemption"]:
        parts['simple_earn_flexible_subscription/redemption'].append(line)
      elif line['Operation'] in ["Binance Convert", "Stablecoins Auto-Conversion"]:
        parts['binance_convert'].append(line)
      elif line["Operation"] == "Small Assets Exchange BNB":
        parts["bnb_small_assets_exchange_lines"].append(line)
      elif line['Operation'] == "BNB Vault Rewards":
        parts['bnb_vault_rewards'].append(line)
      # old binance report puts this in spot, new in funding
      elif line['Operation'] == "Launchpool Earnings Withdrawal":
        parts['launchpool_earnings'].append(line)
      elif line['Operation'] == "Staking Rewards":
        parts['staking_rewards'].append(line)
      elif line['Operation'] == "Simple Earn Flexible Interest":
        parts['simple_earn_flexible'].append(line)
      elif line['Operation'] == "Simple Earn Locked Rewards":
        parts['simple_earn_locked'].append(line)
      elif line['Operation'] == "Cash Voucher Distribution":
        parts['cash_voucher_distribution'].append(line)
      elif line['Operation'] == "Cashback Voucher":
        parts['cashback_voucher'].append(line)
      elif line['Operation'] in {"Commission History", "Commission Rebate"}:
        parts['commission_rebate'].append(line)
      elif line['Operation'] == "Launchpad Token Distribution":
        has_launchpad_buys = True
        parts['all_rest'].append(line)
        # parts['launchpad_token_distribution'].append(line)
      elif line['Operation'] == "Airdrop Assets":
        parts['binance_airdrop_assets'].append(line)
      elif line['Operation'] in ["Token Swap - Redenomination/Rebranding","Asset Recovery", "Distribution", "Token Swap - Distribution"]:
        parts['binance_token_rebranding'].append(line)
      elif line['Operation'] == "Swap Farming Rewards":
        parts['swap_farming_rewards'].append(line)
      elif line['Operation'] in ["Buy", "Sell", "Fee"]:
        parts['binance_trade_v0'].append(line)
      elif line['Operation'] in ["Transaction Buy", "Transaction Spend", "Transaction Sold", "Transaction Revenue", "Transaction Fee"]:
        parts['binance_trade_v1'].append(line)
      elif line['Operation'] in ["Deposit", "Transaction Related", "Buy Crypto With Card"]:
        parts['binance_deposits_and_deposit_buys'].append(line)
      elif line['Operation'] in ["Buy Crypto With Fiat"] and line['Remark'] == "Ref":
        parts['binance_deposits_and_deposit_buys'].append(line)
      elif line['Operation'] in ["Buy Crypto"]:
        parts['binance_fiat_buy_crypto'].append(line)
      elif line['Operation'] in ["Withdraw"]:
        parts['binance_withdraws'].append(line)
      elif line['Operation'] in ["Liquid Swap Add", "Liquidity Farming Remove", "Liquid Swap Sell", "Liquid Swap Add/Sell", "Swap Farming Transaction"]:
        parts['binance_liquid_swap_staking_transactions'].append(line)
      else:
        parts['all_rest'].append(line)
  if has_option_buys:
    print("MANUALLY BINANCE: ADD OPTION BUYS / PNL (late 2021 these were bought from spot but registered in futures-account)")
  if has_launchpad_buys:
    print("MANUALLY BINANCE: ADD LAUNCHPAD SUBSCRIPTION / TOKEN DISTRIBUTION AS A BUY : initial coin offering (ICO)")
  return parts


class BinanceDepositBuyStatusType:
  Completed = "Completed"
  Failed = "Failed"


class BinanceDepositBuyMethodType:
  CreditCard = "Credit Card"
  CashBalance = "Cash Balance"


def extract_deposit_buys_from_binance_deposit_buy_history_file(binance_data_parts_dict, raw_history_csv):
  if raw_history_csv == "" or raw_history_csv is None:
    return binance_data_parts_dict
  with open(raw_history_csv, "r", encoding="utf8") as raw_data_file:
    for line in csv.DictReader(raw_data_file):
      if (   'Method' not in line
          or 'Amount' not in line
          or 'Price' not in line
          or 'Fees' not in line
          or 'Final Amount' not in line
          or 'Status' not in line
          or 'Transaction ID' not in line
      ):
        raise Exception("Invalid binance deposit buy history format:" + str(line))
      if line['Status'] not in [BinanceDepositBuyStatusType.Completed, BinanceDepositBuyStatusType.Failed]:
        raise Exception("Unknown deposit buy status field value: " + line['Status'])
      if line['Status'] != BinanceDepositBuyStatusType.Completed:
        continue

      # extract utc-time from Date(UTC+2)
      utc_time = None
      for key in line.keys():
        if not key.startswith("Date"):
          continue
        value = line[key]
        timezoneOffset = 0
        offset_part = len("Date")
        if not key.startswith("(UTC", offset_part):
          raise Exception("Unrecognized date key for binance deposit buy history: " + key)

        offset_part += len("(UTC")
        if key.startswith(")", offset_part):
          utc_time = isoformat_to_tz_aware(value)
          continue
        if key.startswith("+", offset_part) or key.startswith("-", offset_part):
          timezoneOffset = int(key[offset_part: key.find(")", offset_part)])
          utc_time = isoformat_to_tz_aware(value)
          timezone = datetime.timezone(datetime.timedelta(hours=timezoneOffset))
          utc_time = utc_time.replace(tzinfo=timezone)
        else:
          raise Exception("Unrecognized date key for binance deposit buy history: " + key)
        break
      line['UTC_Time'] = utc_time

      sent_amount, sent_fiat = line['Amount'].split(" ", 1)
      fees_amount, fees_fiat = line['Fees'].split(" ", 1)
      received_amount, received_asset = line['Final Amount'].split(" ", 1)

      if sent_fiat not in GLOBAL_FIAT_TICKERS:
        raise Exception("Unknown deposit buy sent fiat: " + sent_fiat)

      if fees_fiat not in GLOBAL_FIAT_TICKERS:
        raise Exception("Unknown deposit buy fee fiat: " + fees_fiat)

      if received_asset in GLOBAL_FIAT_TICKERS:
        raise Exception("Fiat deposit buy: " + sent_fiat + " -> " + received_asset)

      line['Sent'] = FiatAsset(sent_fiat, decimal.Decimal(sent_amount))
      line['Fee'] = FiatAsset(fees_fiat, decimal.Decimal(fees_amount))
      line['Received'] = CryptoAsset(received_asset, decimal.Decimal(received_amount), CryptoPlatform.Binance)

      # sometimes shortened in the transaction export for some reason. Length usually 32,
      # in transaction report anything from 28 to 31
      transaction_id_short = get_deposit_buy_short_transaction_id(line['Transaction ID'])
      # error for any possible overlaps // probably none!
      line['Used'] = False
      binance_data_parts_dict['binance_deposit_buys_by_transaction_id'][transaction_id_short] = line
  return binance_data_parts_dict


class BinanceLiquidSwapStakeStatusType:
  Success = "success"


def extract_staking_from_liquid_swap_staking_history_file(binance_data_parts_dict, raw_history_csv):
  if raw_history_csv == "" or raw_history_csv is None:
    return binance_data_parts_dict
  print("MANUALLY BINANCE LIQUID SWAP: There may be duplicate STAKE/UNSTAKE-actions in binance liquid swap report. Remove them.")
  with open(raw_history_csv, "r") as raw_data_file:
    for line in csv.DictReader(raw_data_file):
      if (   'Pair' not in line
          or 'Type' not in line
          or 'Amount' not in line
          or 'Portion change' not in line
          or 'Withdrawal Fee' not in line # fee in USD
          or 'Portion Value' not in line # value in USD
          or 'Fee' not in line # fee in staked asset
          or 'status' not in line
          or 'Date(UTC)' not in line
      ):
        raise Exception("Invalid binance liquid swap staking history format:" + str(line))
      if line['status'] not in [BinanceLiquidSwapStakeStatusType.Success]:
        raise Exception("Unknown liquid swap staking history status field value: " + line['status'])
      if line['Type'] not in [BinanceLiquidSwapStakeActionType.Unstake, BinanceLiquidSwapStakeActionType.Stake]:
        raise Exception("Unknown liquid swap staking history type field value: " + line['Type'])
      if line['status'] != BinanceLiquidSwapStakeStatusType.Success:
        continue
      # parse amounts from line['Amount']; example: POND=223.232324BUSD=12.1234
      amounts = []
      i = 0
      amountstr = line['Amount']
      while i < len(amountstr):
        start = i
        while amountstr[i] != "=":
          i += 1
        ticker = amountstr[start:i]
        i += 1
        start = i
        while i < len(amountstr) and amountstr[i] in "0987654321.":
          i += 1
        amount = decimal.Decimal(amountstr[start:i])
        if ticker in GLOBAL_FIAT_TICKERS:
          amounts.append(FiatAsset(ticker, amount))
        else:
          amounts.append(CryptoAsset(ticker, amount, CryptoPlatform.Binance))

      line['UTC_Time'] = isoformat_to_tz_aware(line['Date(UTC)'])
      staking_pair_coin = line['Pair'] + "liquidstake"
      if line['Type'] == BinanceLiquidSwapStakeActionType.Stake:
        value_count = decimal.Decimal(len(amounts))
        for amount, net_worth in zip(amounts, FiatAsset("USD", decimal.Decimal(line['Portion Value'])).split_into_amounts(len(amounts))):
          # net_worth = FiatAsset("USD", decimal.Decimal(line['Portion Value'])/value_count)
          cline = dict(line)
          cline['Sent'] = amount
          cline['SentNetWorth'] = net_worth
          cline['Received'] = CryptoAsset(
            staking_pair_coin,
            (abs(decimal.Decimal(line['Portion change']))/value_count),
            CryptoPlatform.Binance
          )
          cline['ReceivedNetWorth'] = net_worth
          if len(amounts) > 1 and line['Fee'] not in ["- -","0E-8"]:
            raise NotImplementedError()
          cline['Fee'] = CryptoAsset(amount.coin, (decimal.Decimal(0) if line['Fee'] == "- -" else decimal.Decimal(line['Fee'])) / value_count, CryptoPlatform.Binance)
          if cline['Withdrawal Fee'] != "- -":
            raise NotImplementedError()
          binance_data_parts_dict['binance_liquid_swap_staking_history'].append(cline)
      elif line['Type'] == BinanceLiquidSwapStakeActionType.Unstake:
        value_count = decimal.Decimal(len(amounts))
        for amount, net_worth in zip(amounts, FiatAsset("USD", decimal.Decimal(line['Portion Value'])).split_into_amounts(len(amounts))):
          # net_worth = FiatAsset("USD", decimal.Decimal(line['Portion Value'])/value_count)
          cline = dict(line)
          cline['Sent'] = CryptoAsset(
            staking_pair_coin,
            (abs(decimal.Decimal(line['Portion change']))/value_count),
            CryptoPlatform.Binance
          )
          cline['SentNetWorth'] = net_worth
          cline['Received'] = amount
          cline['ReceivedNetWorth'] = net_worth
          if len(amounts) > 1 and line['Fee'] not in ["- -","0E-8"]:
            raise NotImplementedError()
          cline['Fee'] = CryptoAsset(amount.coin, (decimal.Decimal(0) if line['Fee'] == "- -" else decimal.Decimal(line['Fee'])) / value_count, CryptoPlatform.Binance)
          # cline['Fee'] = FiatAsset("USD", (decimal.Decimal(0) if line['Fee'] == "- -" else decimal.Decimal(line['Fee'])) / value_count)
          if cline['Withdrawal Fee'] != "- -":
            raise NotImplementedError()
          binance_data_parts_dict['binance_liquid_swap_staking_history'].append(cline)
  return binance_data_parts_dict


def bnb_small_assets_exchange_to_generic_transactions(binance_dicts, binance_spot_wallet_id):
  bnbs = []
  small_assets = []
  for line in binance_dicts:
    asset = abs(line['Asset'])
    net_worth = get_EUR_price_for_coin(line['UTC_Time'], asset.coin, asset.value)
    if line["Coin"] == "BNB":
      bnbs.append((line, net_worth))
    else:
      small_assets.append((line, net_worth))
  
  bnbs = sorted(bnbs, key=lambda x: (x[0]['UTC_Time'], x[1].value if x[1] is not None else decimal.Decimal('0')))
  small_assets = sorted(small_assets, key=lambda x: (x[0]['UTC_Time'], x[1].value if x[1] is not None else decimal.Decimal('0')))

  transactions = []
  for small_asset_pair, bnb_pair in zip(small_assets, bnbs):
    small_asset, small_asset_net_worth = small_asset_pair
    bnb, bnb_net_worth = bnb_pair
    valueasset = abs(small_asset['Asset'])
    bnbasset = abs(bnb['Asset'])
    source_remark = " ".join([small_asset['Remark'], bnb['Remark']]).strip()
    if valueasset.type == AssetType.Fiat:
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.Buy,
        UTC_Time=bnb['UTC_Time'],
        source_time_string=tz_aware_to_unknown_tz_isoformat(bnb['UTC_Time']),
        source_transaction_id="",
        source_transaction_note=source_remark,
        remark="Binance BNB small assets exchange",
        sent=valueasset,
        sent_net_worth=small_asset_net_worth,
        sent_wallet_id=binance_spot_wallet_id,
        received=bnbasset,
        received_net_worth=bnb_net_worth,
        received_wallet_id=binance_spot_wallet_id,
      )
      transactions.append(transaction)
    else:
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.Trade,
        UTC_Time=bnb['UTC_Time'],
        source_time_string=tz_aware_to_unknown_tz_isoformat(bnb['UTC_Time']),
        source_transaction_id="",
        source_transaction_note=source_remark,
        remark="Binance BNB small assets exchange",
        sent=valueasset,
        sent_net_worth=bnb_net_worth,
        sent_wallet_id=binance_spot_wallet_id,
        received=bnbasset,
        received_net_worth=bnb_net_worth,
        received_wallet_id=binance_spot_wallet_id,
      )
      transactions.append(transaction)
  return transactions


class BinanceTradeType(enum.Enum):
  NoFee = enum.auto()
  Fee = enum.auto()


@dataclasses.dataclass
class BinanceTrade:
  sent: dict
  received: dict
  fee: None | dict = None

  @property
  def type(self):
    if self.fee is None:
      return BinanceTradeType.NoFee
    return BinanceTradeType.Fee


def binance_collect_linear_trades(linear_trades, binance_wallet_id, remark_prefix):
  transactions = []
  transaction_time = None

  for trade in linear_trades:
    sent = abs(trade.sent['Asset'])
    received = abs(trade.received['Asset'])
    fee = None
    transaction_time = max(trade.sent['UTC_Time'], trade.received['UTC_Time'])
    source_remark = " ".join([trade.sent['Operation'], trade.sent['Remark'], trade.received['Remark']])
    if trade.type == BinanceTradeType.Fee:
      fee = abs(trade.fee['Asset'])
      transaction_time = max(transaction_time, trade.fee['UTC_Time'])
      source_remark = " ".join([source_remark, trade.fee['Remark']])
    elif trade.type == BinanceTradeType.NoFee:
      fee = FiatAsset("EUR",decimal.Decimal())
    else:
      raise Exception("Not a valid type: " + trade.type)
    sent_net_worth = get_EUR_price_for_coin(transaction_time, sent.coin, sent.value)
    received_net_worth = get_EUR_price_for_coin(transaction_time, received.coin, received.value)
    if sent_net_worth is None:
      sent_net_worth = received_net_worth
    if received_net_worth is None:
      received_net_worth = sent_net_worth
    fee_net_worth = get_EUR_price_for_coin(transaction_time, fee.coin, fee.value)
    if sent.type == AssetType.Fiat and received.type == AssetType.Fiat:
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.Trade,
        UTC_Time=transaction_time,
        source_time_string=tz_aware_to_unknown_tz_isoformat(transaction_time),
        source_transaction_id="",
        source_transaction_note=source_remark.strip(),
        remark=f"{remark_prefix} BOTH FIAT",
        sent=sent,
        sent_net_worth=sent_net_worth,
        sent_wallet_id=binance_wallet_id,
        received=received,
        received_net_worth=received_net_worth,
        received_wallet_id=binance_wallet_id,
        fee=fee,
        fee_net_worth=fee_net_worth,
        fee_wallet_id=binance_wallet_id
      )
      transactions.append(transaction)
    elif sent.type == AssetType.Fiat:
      fee_included_in_received = False
      if fee.type == AssetType.Crypto and fee.coin == received.coin:
        fee_included_in_received = True
        if fee_net_worth is None and received_net_worth is not None:
          fiat = received_net_worth.coin
          price = received_net_worth.value / received.value
          fee_net_worth = FiatAsset.from_approximate_value(fiat, price*fee.value)
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.Buy,
        UTC_Time=transaction_time,
        source_time_string=tz_aware_to_unknown_tz_isoformat(transaction_time),
        source_transaction_id="",
        source_transaction_note=source_remark.strip(),
        remark=f"{remark_prefix} buy with fiat",
        sent=sent,
        sent_net_worth=sent_net_worth,
        sent_wallet_id=binance_wallet_id,
        received=received,
        received_net_worth=received_net_worth,
        received_wallet_id=binance_wallet_id,
        fee=fee,
        fee_net_worth=fee_net_worth,
        fee_wallet_id=binance_wallet_id,
        fee_included_in_received=fee_included_in_received,
      )
      transactions.append(transaction)
    elif received.type == AssetType.Fiat:
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.Sell,
        UTC_Time=transaction_time,
        source_time_string=tz_aware_to_unknown_tz_isoformat(transaction_time),
        source_transaction_id="",
        source_transaction_note=source_remark.strip(),
        remark=f"{remark_prefix} sell to fiat",
        sent=sent,
        sent_net_worth=sent_net_worth,
        sent_wallet_id=binance_wallet_id,
        received=received,
        received_net_worth=received_net_worth,
        received_wallet_id=binance_wallet_id,
        fee=fee,
        fee_net_worth=fee_net_worth,
        fee_wallet_id=binance_wallet_id
      )
      transactions.append(transaction)
    else:
      fee_included_in_received = False
      if fee.type == AssetType.Crypto and fee.coin == received.coin:
        fee_included_in_received = True
        if fee_net_worth is None and received_net_worth is not None:
          fiat = received_net_worth.coin
          price = received_net_worth.value / received.value
          fee_net_worth = FiatAsset.from_approximate_value(fiat, price*fee.value)
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.Trade,
        UTC_Time=transaction_time,
        source_time_string=tz_aware_to_unknown_tz_isoformat(transaction_time),
        source_transaction_id="",
        source_transaction_note=source_remark.strip(),
        remark=f"{remark_prefix}",
        sent=sent,
        sent_net_worth=sent_net_worth,
        sent_wallet_id=binance_wallet_id,
        received=received,
        received_net_worth=received_net_worth,
        received_wallet_id=binance_wallet_id,
        fee=fee,
        fee_net_worth=fee_net_worth,
        fee_wallet_id=binance_wallet_id,
        fee_included_in_received=fee_included_in_received,
      )
      transactions.append(transaction)
  return transactions


def binance_convert_to_generic_transactions(binance_dicts, binance_wallet_id):
  converts_by_date = ([], [])
  for line in binance_dicts:
    if decimal.Decimal(line["Change"]) < 0:
      converts_by_date[0].append(line)
    else:
      converts_by_date[1].append(line)

  converts_by_date[0].sort(key=lambda x: x["UTC_Time"])
  converts_by_date[1].sort(key=lambda x: x["UTC_Time"])
  linear_trades = []
  for sent, received in zip(converts_by_date[0], converts_by_date[1]):
    linear_trades.append(BinanceTrade(sent, received))
  return binance_collect_linear_trades(linear_trades, binance_wallet_id, "Binance Convert")


def binance_futures_asset_convert_to_generic_transactions(binance_dicts, binance_futures_wallet_id):
  converts_by_date = ([], [])
  for line in binance_dicts:
    if decimal.Decimal(line["Change"]) < 0:
      converts_by_date[0].append(line)
    else:
      converts_by_date[1].append(line)

  converts_by_date[0].sort(key=lambda x: x["UTC_Time"])
  converts_by_date[1].sort(key=lambda x: x["UTC_Time"])
  linear_trades = []
  for sent, received in zip(converts_by_date[0], converts_by_date[1]):
    linear_trades.append(BinanceTrade(sent, received))
  return binance_collect_linear_trades(linear_trades, binance_futures_wallet_id, "Binance Convert")


def binance_reward_types_to_generic_transactions(
    description: str,
    type: str, # TransactionType
    binance_wallet_id,
    binance_dicts,
):
  transactions = []
  for line in binance_dicts:
    asset = line['Asset']
    net_worth = get_EUR_price_for_coin(line['UTC_Time'], asset.coin, asset.value)
    if net_worth is None and asset.coin in BINANCE_LAUNCHPOOL_COIN_REWARD_BEFORE_LISTING and BINANCE_LAUNCHPOOL_COIN_REWARD_BEFORE_LISTING[asset.coin]['listing_time'] > line['UTC_Time']:
      net_worth = get_EUR_price_for_coin(BINANCE_LAUNCHPOOL_COIN_REWARD_BEFORE_LISTING[asset.coin]['listing_time'], asset.coin, asset.value)
    if net_worth is None:
      print(f"WARN: Putting 0 worth for reward {str(asset)} at {(line['UTC_Time']).isoformat(sep=' ')}")
      net_worth = FiatAsset("EUR", decimal.Decimal('0'))
    transaction = Transaction(
      id=get_id(),
      type=type,
      UTC_Time=line['UTC_Time'],
      source_time_string=tz_aware_to_unknown_tz_isoformat(line['UTC_Time']),
      source_transaction_id="",
      source_transaction_note=line['Remark'],
      remark=description,
      received=asset,
      received_net_worth=net_worth,
      received_wallet_id=binance_wallet_id,
    )
    transactions.append(transaction)
  return transactions


TRADE_TIMEDELTA_SLIP = datetime.timedelta(seconds=2)


def match_binance_trade_sents_and_receiveds(sents, receiveds):
  if len(sents) != len(receiveds):
    raise Exception("Binance trade sent and received -counts not matching: ", len(sents), len(receiveds))
  trades = []
  for sent, received in zip(sents, receiveds):
    # sents and receiveds are always equal in numbers. if one is missing, there is an error in the binance export
    # there should not be much slip between the times
    if abs(received['UTC_Time'] - sent['UTC_Time']) > TRADE_TIMEDELTA_SLIP:
      raise Exception("Binance trade export sents and receiveds time not matching: ", received['UTC_Time'], sent['UTC_Time'])
    trades.append(BinanceTrade(sent, received))
  return trades


def binance_trade_v0_to_generic_transactions(binance_dicts, binance_wallet_id):
  buys = []
  sells = []
  fees = []
  for line in sorted(binance_dicts, key=lambda x: x['UTC_Time']):
    if line['Operation'] == "Buy":
      buys.append(line)
    elif line['Operation'] == "Sell":
      sells.append(line)
    elif line['Operation'] == 'Fee':
      fees.append(line)
    else:
      raise NotImplementedError()

  # try to ensure that most equal values are matched together by sorting value in ascending order
  buys.sort(key=lambda x: (x['UTC_Time'], x['Asset'].coin, abs(x['Asset']).value))
  sells.sort(key=lambda x: (x['UTC_Time'], x['Asset'].coin, abs(x['Asset']).value))
  fees.sort(key=lambda x: (x['UTC_Time'], x['Asset'].coin, abs(x['Asset']).value))


  # buys and sells are always equal in numbers. if one is missing, there is an error in the binance export
  if len(buys) != len(sells):
    raise Exception("Binance trade v0 export buys and sells not matching: ", len(buys), len(sells))
  nofeetrades = match_binance_trade_sents_and_receiveds(sells, buys)

  # merge with fees
  linear_trades = []
  f = 0
  for nofeetrade in nofeetrades:
    fee = None
    if f < len(fees):
      fee = fees[f]
    if (fee is None
        or (abs(nofeetrade.received['UTC_Time'] - fee['UTC_Time']) > TRADE_TIMEDELTA_SLIP
            and abs(nofeetrade.sent['UTC_Time'] - fee['UTC_Time']) > TRADE_TIMEDELTA_SLIP
           )):
      linear_trades.append(nofeetrade)
      continue
    linear_trades.append(BinanceTrade(nofeetrade.sent, nofeetrade.received, fee))
    f += 1

  if (f < len(fees)):
    raise Exception("Binance trade v0 export BUYS, SELLS AND FEES NOT MATCHED CORRECTLY")

  return binance_collect_linear_trades(linear_trades, binance_wallet_id, "Binance trade v0")


def binance_trade_v1_to_generic_transactions(binance_dicts, binance_wallet_id):
  buysents = []
  buyreceiveds = []
  sellsents = []
  sellreceiveds = []
  fees = []
  for line in sorted(binance_dicts, key=lambda x: x['UTC_Time']):
    if line['Operation'] == "Transaction Spend":
      buysents.append(line)
    elif line['Operation'] == "Transaction Buy":
      buyreceiveds.append(line)
    elif line['Operation'] == "Transaction Sold":
      sellsents.append(line)
    elif line['Operation'] == "Transaction Revenue":
      sellreceiveds.append(line)
    elif line['Operation'] == 'Transaction Fee':
      fees.append(line)
    else:
      raise NotImplementedError()

  # try to ensure that most equal values are matched together by sorting value in ascending order
  buysents.sort(key=lambda x: (x['UTC_Time'], x['Asset'].coin, abs(x['Asset']).value))
  buyreceiveds.sort(key=lambda x: (x['UTC_Time'], x['Asset'].coin, abs(x['Asset']).value))
  sellsents.sort(key=lambda x: (x['UTC_Time'], x['Asset'].coin, abs(x['Asset']).value))
  sellreceiveds.sort(key=lambda x: (x['UTC_Time'], x['Asset'].coin, abs(x['Asset']).value))
  fees.sort(key=lambda x: (x['UTC_Time'], x['Asset'].coin, abs(x['Asset']).value))

  linear_trades = []

  # buys and sells are always equal in numbers. if one is missing, there is an error in the binance export
  if len(buysents) != len(buyreceiveds):
    raise Exception("Binance trade v1 export buys not equal: ", len(buysents), len(buyreceiveds))
  if len(sellsents) != len(sellreceiveds):
    raise Exception("Binance trade v1 export sells not equal: ", len(sellsents), len(sellreceiveds))
  if len(fees) > (len(buysents) + len(sellsents)):
    raise Exception("Binance trade v1 export fees not matching: ", len(fees), (len(buysents) + len(sellsents)))
  nofeebuys = match_binance_trade_sents_and_receiveds(buysents, buyreceiveds)
  nofeesells = match_binance_trade_sents_and_receiveds(sellsents, sellreceiveds)
  nofeetrades = sorted([*nofeebuys, *nofeesells],key=lambda x: (x.received['UTC_Time'], x.received['Asset'].value))

  # merge with fees
  linear_trades = []
  fi = 0
  for nofeetrade in nofeetrades:
    fee = None
    if fi < len(fees):
      fee = fees[fi]
    # a fee might be missing from a trade, so that needs to be checked
    if (fee == None
        or (abs(nofeetrade.received['UTC_Time'] - fee['UTC_Time']) > TRADE_TIMEDELTA_SLIP
            and abs(nofeetrade.sent['UTC_Time'] - fee['UTC_Time']) > TRADE_TIMEDELTA_SLIP
           )
    ):
      linear_trades.append(nofeetrade)
      continue
    linear_trades.append(BinanceTrade(nofeetrade.sent, nofeetrade.received, fee))
    fi += 1
  if (fi < len(fees)):
    raise Exception("Binance trade v1 export BUYS, SELLS AND FEES NOT MATCHED CORRECTLY")

  return binance_collect_linear_trades(linear_trades, binance_wallet_id, "Binance trade v1")

def binance_fiat_buy_crypto_to_generic_transactions(binance_spot_id, binance_dicts):
  #example:
  #12345678,2023-01-28 15:58:40,Spot,Buy Crypto,EUR,19.62000000,N12345678901234567890123456
  #12345678,2023-01-28 15:58:42,Spot,Buy Crypto,EUR,-19.62000000,N12345678901234567890123456
  #12345678,2023-01-28 15:58:42,Spot,Buy Crypto,USDT,21.03803895,N12345678901234567890123456
  if len(binance_dicts) == 0:
    return []
  deposits = []
  sents = []
  receiveds = []
  for line in sorted(binance_dicts, key=lambda x: x['UTC_Time']):
    if line['Asset'].type == AssetType.Fiat and line['Asset'].value < 0:
      sents.append(line)
    elif line['Asset'].type == AssetType.Fiat:
      deposits.append(line)
    else:
      receiveds.append(line)
  print(str(NotImplementedError()))
  raise NotImplementedError()


def get_deposit_buy_short_transaction_id(id_str):
  # sometimes shortened in the transaction export for some reason. Length usually 32,
  # in transaction report anything from 28 to 31
  return id_str[0:28]


def binance_deposits_and_deposit_buys_to_generic_transactions(binance_dicts, deposit_buy_transactions_dict= {}, binance_spot_wallet_id="binance_spot", fiat_wallet_id="fiat_wallet"):
  transactions = []
  deposits_FIAT = []
  deposits_CRYPTO = []
  transaction_related_FIAT = []
  transaction_related_CRYPTO = []
  lonely_buy_with_fiat = []
  for line in sorted(binance_dicts,key=lambda x: x['UTC_Time']):
    if line['Operation'] == "Deposit" and line['Asset'].type == AssetType.Fiat:
      deposits_FIAT.append(line)
    elif line['Operation'] == "Deposit":
      deposits_CRYPTO.append(line)
    elif line['Operation'] == "Transaction Related" and line['Asset'].type == AssetType.Fiat:
      transaction_related_FIAT.append(line)
    elif line['Operation'] == "Transaction Related":
      transaction_related_CRYPTO.append(line)
    elif line['Operation'] == "Buy Crypto With Card" and line['Asset'].type == AssetType.Fiat:
      transaction_related_FIAT.append(line)
    elif line['Operation'] == "Buy Crypto With Card":
      transaction_related_CRYPTO.append(line)
    elif line['Operation'] == "Buy Crypto With Fiat" and line['Remark'] == "Ref":
      lonely_buy_with_fiat.append(line)
    else:
      raise NotImplementedError()

  for deposit in deposits_CRYPTO:
    transaction = Transaction(
      id=get_id(),
      type= TransactionType.UnknownReceive,
      UTC_Time=deposit['UTC_Time'],
      source_transaction_id="",
      source_transaction_note=deposit['Remark'],
      source_time_string=tz_aware_to_unknown_tz_isoformat(deposit['UTC_Time']),
      remark="Binance deposit crypto",
      received=deposit['Asset'],
      received_net_worth=get_EUR_price_for_coin(deposit['UTC_Time'], deposit['Asset'].coin, deposit['Asset'].value),
      received_wallet_id=binance_spot_wallet_id,
    )
    transactions.append(transaction)
  for deposit in deposits_FIAT:
    # these should not be shown in any report
    # TODO: implement balance update for fiat
    transaction = Transaction(
      id=get_id(),
      type= TransactionType.Transfer,
      UTC_Time=deposit['UTC_Time'],
      source_transaction_id="",
      source_transaction_note=deposit['Remark'],
      source_time_string=tz_aware_to_unknown_tz_isoformat(deposit['UTC_Time']),
      remark="Binance deposit fiat",
      sent=deposit['Asset'],
      sent_net_worth=get_EUR_price_for_coin(deposit['UTC_Time'], deposit['Asset'].coin, deposit['Asset'].value),
      sent_wallet_id=fiat_wallet_id,
      received=deposit['Asset'],
      received_net_worth=get_EUR_price_for_coin(deposit['UTC_Time'], deposit['Asset'].coin, deposit['Asset'].value),
      received_wallet_id=binance_spot_wallet_id,
    )
    transactions.append(transaction)

  # sort deposit buys by time, ordered set: key is the value
  # NOTE: the time might not be same between the deposit history report and transaction export due to timezone marking differences
  deposit_buy_transactions_sorted = {x['Transaction ID']: x for x in sorted(deposit_buy_transactions_dict.values(), key=lambda x: x['UTC_Time'])}

  for fiat, crypto in zip(transaction_related_FIAT, transaction_related_CRYPTO):
    # binance usually saves transaction id for deposit buys in the remark-field
    if fiat['Remark'] != crypto['Remark']:
      raise Exception("Remark not matching for transaction related ")
    possible_transaction_id = get_deposit_buy_short_transaction_id(fiat['Remark'])
    if (possible_transaction_id not in deposit_buy_transactions_dict):
      # Might be a transaction without a transaction id in the remark if early 2021. Try to match to a deposit buy transaction
      for deposit_buy_transaction in list(deposit_buy_transactions_sorted.values()):
        # For some reason there is a buggy fiat value in transaction export, and it shows clearly a different
        # value in the deposit buy history report. That's why we compare only approximate values.
        deposit_history_spend_value = abs(deposit_buy_transaction['Sent'] - deposit_buy_transaction['Fee'])
        if (abs(abs(fiat['Asset']) - deposit_history_spend_value).value < decimal.Decimal(1)
            and crypto['Asset'] == deposit_buy_transaction['Received']):
          if (deposit_buy_transaction['Used']):
            raise Exception("Deposit buy used multiple times")
          deposit_buy_transaction['Used'] = True
          # Use values from the deposit history record, as those are correct.
          sent = abs(deposit_buy_transaction['Sent'])
          received = abs(deposit_buy_transaction['Received'])
          fee = abs(deposit_buy_transaction['Fee'])
          transaction = Transaction(
            id=get_id(),
            type= TransactionType.Buy,
            UTC_Time=fiat['UTC_Time'],
            source_time_string=tz_aware_to_unknown_tz_isoformat(fiat['UTC_Time']),
            source_transaction_id=deposit_buy_transaction['Transaction ID'],
            source_transaction_note="",
            remark="Binance deposit buy: fiat to crypto - matched by value",
            sent=sent,
            sent_net_worth=sent,
            sent_wallet_id=fiat_wallet_id,
            received=received,
            received_wallet_id=binance_spot_wallet_id,
            received_net_worth=sent-fee,
            fee=fee,
            fee_net_worth=fee,
            fee_wallet_id=fiat_wallet_id,
            fee_included_in_sent=True
          )
          transactions.append(transaction)
          deposit_buy_transactions_sorted.pop(deposit_buy_transaction['Transaction ID'], None)
          break
      else:
        raise Exception("Deposit buy incomplete information")
    else:
      deposit_buy_transaction = deposit_buy_transactions_dict[possible_transaction_id]
      deposit_buy_transactions_sorted.pop(deposit_buy_transaction['Transaction ID'],None)
      if (deposit_buy_transaction['Used']):
        raise Exception("Deposit buy used multiple times")
      deposit_buy_transaction['Used'] = True
      # Use values from the deposit history record, as those are correct.
      sent = abs(deposit_buy_transaction['Sent'])
      received = abs(deposit_buy_transaction['Received'])
      fee = abs(deposit_buy_transaction['Fee'])
      transaction = Transaction(
        id=get_id(),
        type= TransactionType.Buy,
        UTC_Time=fiat['UTC_Time'],
        source_time_string=tz_aware_to_unknown_tz_isoformat(fiat['UTC_Time']),
        source_transaction_id=deposit_buy_transaction['Transaction ID'],
        source_transaction_note="",
        remark="Binance deposit buy: fiat to crypto - matched by id",
        sent=sent,
        sent_net_worth=sent,
        sent_wallet_id=fiat_wallet_id,
        received=received,
        received_wallet_id=binance_spot_wallet_id,
        received_net_worth=sent-fee,
        fee=fee,
        fee_net_worth=fee,
        fee_wallet_id=fiat_wallet_id,
        fee_included_in_sent=True
      )
      transactions.append(transaction)
  deposit_buys_left = sorted(deposit_buy_transactions_sorted.values(), key=lambda x: x['UTC_Time'])
  for buy_with_fiat_crypto, deposit_buy_transaction in zip(sorted(lonely_buy_with_fiat, key=lambda x : x['UTC_Time']), deposit_buys_left):
    sent = abs(deposit_buy_transaction['Sent'])
    received = abs(deposit_buy_transaction['Received'])
    fee = abs(deposit_buy_transaction['Fee'])
    if buy_with_fiat_crypto['Asset'] == received:
      deposit_buy_transactions_sorted.pop(deposit_buy_transaction['Transaction ID'],None)
      transaction = Transaction(
        id=get_id(),
        type= TransactionType.Buy,
        UTC_Time=fiat['UTC_Time'],
        source_time_string=tz_aware_to_unknown_tz_isoformat(fiat['UTC_Time']),
        source_transaction_id=deposit_buy_transaction['Transaction ID'],
        source_transaction_note="",
        remark="Binance deposit buy: fiat to crypto - crypto matched by value",
        sent=sent,
        sent_net_worth=sent,
        sent_wallet_id=fiat_wallet_id,
        received=received,
        received_wallet_id=binance_spot_wallet_id,
        received_net_worth=sent-fee,
        fee=fee,
        fee_net_worth=fee,
        fee_wallet_id=fiat_wallet_id,
        fee_included_in_sent=True
      )
      transactions.append(transaction)

  if len(list(deposit_buy_transactions_sorted.values())) > 0:
    for tr in deposit_buy_transactions_sorted:
      print(tr)
    raise Exception("Some deposit buys were not handled")
  return transactions


def binance_withdraws_to_generic_transactions(binance_dicts, binance_spot_wallet_id, fiat_wallet_id):
  transactions = []
  withdraws_FIAT = []
  withdraws_CRYPTO = []
  for line in binance_dicts:
    if line['Asset'].type == AssetType.Fiat:
      withdraws_FIAT.append(line)
    else:
      withdraws_CRYPTO.append(line)

  for withdraw in withdraws_CRYPTO:
    asset = abs(withdraw['Asset'])
    transaction = Transaction(
      id=get_id(),
      type= TransactionType.UnknownSend,
      UTC_Time=withdraw['UTC_Time'],
      source_transaction_id="",
      source_transaction_note=withdraw['Remark'],
      source_time_string=tz_aware_to_unknown_tz_isoformat(withdraw['UTC_Time']),
      remark="Binance withdraw crypto",
      sent=asset,
      sent_net_worth=get_EUR_price_for_coin(withdraw['UTC_Time'], asset.coin, asset.value),
      sent_wallet_id=binance_spot_wallet_id,
    )
    transactions.append(transaction)
  for withdraw in withdraws_FIAT:
    asset = abs(withdraw['Asset'])
    transaction = Transaction(
      id=get_id(),
      type= TransactionType.Transfer,
      UTC_Time=withdraw['UTC_Time'],
      source_transaction_id="",
      source_transaction_note=withdraw['Remark'],
      source_time_string=tz_aware_to_unknown_tz_isoformat(withdraw['UTC_Time']),
      remark="Binance withdraw fiat",
      sent=asset,
      sent_net_worth=get_EUR_price_for_coin(withdraw['UTC_Time'], asset.coin, asset.value),
      sent_wallet_id=binance_spot_wallet_id,
      received=asset,
      received_net_worth=get_EUR_price_for_coin(withdraw['UTC_Time'], asset.coin, asset.value),
      received_wallet_id=fiat_wallet_id,
    )
    transactions.append(transaction)
  return transactions


class BinanceLiquidSwapStakeActionType:
  Stake = "STAKE"
  Unstake = "UNSTAKE"


LIQUID_SWAP_TIMEDELTA_SLIP = datetime.timedelta(seconds=60)


def binance_liquid_swap_staking_history_to_generic_transactions(staking_transactions, stake_unstake_actions, binance_wallet_id):
  staking_transactions = sorted(staking_transactions, key=lambda x: x['UTC_Time'])
  stake_unstake_actions = sorted(stake_unstake_actions, key=lambda x: x['UTC_Time'])
  itr = 0
  used_transaction_indices = set()
  transactions = []
  for action in stake_unstake_actions:
    if action['Type'] == BinanceLiquidSwapStakeActionType.Stake:
      sent = abs(action['Sent'])
      sent_net_worth = get_EUR_price_for_asset(action['UTC_Time'], abs(action['SentNetWorth']))
      received = abs(action['Received'])
      received_net_worth = get_EUR_price_for_asset(action['UTC_Time'], abs(action['ReceivedNetWorth']))
      fee = abs(action['Fee'])
      while itr in used_transaction_indices:
        itr += 1
      i = itr
      include_fee = False
      while i < len(staking_transactions):
        transaction = staking_transactions[i]
        if transaction['Operation'] in ["Liquid Swap Add", "Liquid Swap Add/Sell"]:
          if transaction['Operation'] == "Liquid Swap Add/Sell":
            include_fee = True
          asset = abs(transaction['Asset'])
          if (asset == sent or (asset.coin == sent.coin == fee.coin and asset.value == (sent.value + fee.value))):
            used_transaction_indices.add(i)
            break
        i += 1
      real_sent = sent
      if (include_fee):
        real_sent = sent + fee
        fee_net_worth = (sent_net_worth / sent.value * fee.value).as_approximate()
        transaction = Transaction(
          id= get_id(),
          type= TransactionType.Trade,
          UTC_Time=action['UTC_Time'],
          source_time_string=action['Date(UTC)'],
          source_transaction_id="",
          source_transaction_note="",
          remark="Binance liquid swap stake - included fee",
          sent=real_sent,
          sent_net_worth=sent_net_worth + fee_net_worth,
          sent_wallet_id=binance_wallet_id,
          received=received,
          received_net_worth=received_net_worth,
          received_wallet_id=binance_wallet_id,
          fee=fee,
          fee_net_worth=fee_net_worth,
          fee_wallet_id=binance_wallet_id,
          fee_included_in_sent=True
        )
        transactions.append(transaction)
      else:
        # real_sent = sent - fee
        real_sent = sent
        fee_net_worth = (sent_net_worth / sent.value * fee.value).as_approximate()
        transaction = Transaction(
          id= get_id(),
          type= TransactionType.Trade,
          UTC_Time=action['UTC_Time'],
          source_time_string=action['Date(UTC)'],
          source_transaction_id="",
          source_transaction_note="",
          remark="Binance liquid swap stake - implicit fee",
          sent=real_sent,
          sent_net_worth=sent_net_worth,
          sent_wallet_id=binance_wallet_id,
          received=received,
          received_net_worth=received_net_worth,
          received_wallet_id=binance_wallet_id,
          fee=fee,
          fee_net_worth=fee_net_worth,
          fee_wallet_id=binance_wallet_id,
          fee_included_in_sent=True
        )
        transactions.append(transaction)

    elif action['Type'] == BinanceLiquidSwapStakeActionType.Unstake:
      sent = abs(action['Sent'])
      sent_net_worth = get_EUR_price_for_asset(action['UTC_Time'], abs(action['SentNetWorth']))
      received = abs(action['Received'])
      received_net_worth = get_EUR_price_for_asset(action['UTC_Time'], abs(action['ReceivedNetWorth']))
      fee = abs(action['Fee'])
      fee_net_worth = None
      if fee.value == decimal.Decimal('0'):
        fee = None
        fee_net_worth = None

      unstake_transaction = Transaction(
        id= get_id(),
        type= TransactionType.Trade,
        UTC_Time=action['UTC_Time'],
        source_time_string=action['Date(UTC)'],
        source_transaction_id="",
        source_transaction_note="",
        remark="Binance liquid swap unstake",
        sent=sent,
        sent_net_worth=sent_net_worth,
        sent_wallet_id=binance_wallet_id,
        received=received,
        received_net_worth=received_net_worth,
        received_wallet_id=binance_wallet_id,
        fee=fee,
        fee_net_worth=fee_net_worth,
        fee_wallet_id=binance_wallet_id,
        fee_included_in_sent=False,
        fee_included_in_received=True,
      )
      transactions.append(unstake_transaction)
      while itr in used_transaction_indices:
        itr += 1
      i = itr
      while i < len(staking_transactions):
        transaction = staking_transactions[i]
        if transaction['Operation'] in ["Liquidity Farming Remove"]:
          asset = abs(transaction['Asset'])
          if (asset == received or (asset.coin == received.coin and asset.value == (received.value))):
            used_transaction_indices.add(i)
            break
        i += 1
    else:
      raise Exception("Unrecognized liquid swap stake action")

  liquid_swap_add_sell = []
  liquid_swap_farming_transaction = []
  for i in range(itr, len(staking_transactions)):
    if i not in used_transaction_indices:
      transaction = staking_transactions[i]
      if transaction['Operation'] == "Swap Farming Transaction":
        liquid_swap_farming_transaction.append(transaction)
        used_transaction_indices.add(i)
      elif transaction['Operation'] in ["Liquid Swap Add/Sell", "Liquid Swap Sell"]:
        liquid_swap_add_sell.append(transaction)
        used_transaction_indices.add(i)
  if len(liquid_swap_add_sell) != len(liquid_swap_farming_transaction):
    raise Exception("Not matchable liquid swap transactions. Missing liquid swap information; import liquid swap history report.")
  for sale, farm_transaction in zip(liquid_swap_add_sell, liquid_swap_farming_transaction):
    if abs(sale["UTC_Time"] - farm_transaction["UTC_Time"]) > LIQUID_SWAP_TIMEDELTA_SLIP:
      raise Exception("Binance Liquid Swap Trade sents and receiveds time not matching: ", farm_transaction['UTC_Time'], sale['UTC_Time'])
    sent = abs(sale["Asset"])
    received = abs(farm_transaction["Asset"])
    transaction = Transaction(
      id= get_id(),
      type= (
        TransactionType.Trade 
        if sent.type == AssetType.Crypto and received.type == AssetType.Crypto 
        else (TransactionType.Buy 
              if sent.type == AssetType.Fiat
              else TransactionType.Sell)
      ),
      UTC_Time=farm_transaction['UTC_Time'],
      source_time_string=tz_aware_to_unknown_tz_isoformat(farm_transaction['UTC_Time']),
      source_transaction_id="",
      source_transaction_note=" ".join([sale['Remark'], farm_transaction['Remark']]).strip(),
      remark="Binance Liquid Swap Trade",
      sent=sent,
      sent_net_worth=get_EUR_price_for_coin(farm_transaction['UTC_Time'], sent.coin, sent.value),
      sent_wallet_id=binance_wallet_id,
      received=received,
      received_net_worth=get_EUR_price_for_coin(farm_transaction['UTC_Time'], received.coin, received.value),
      received_wallet_id=binance_wallet_id,
    )
    transactions.append(transaction)

  for i in range(itr, len(staking_transactions)):
    if (i not in used_transaction_indices):
      print(staking_transactions[i])
      raise Exception("Not handled liquid swap line")
  return transactions


def write_binance_export_file(output_csv_name, dicts):
  with open(output_csv_name, "w", newline='') as export_file:
    export_writer = csv.DictWriter(export_file, BINANCE_TRANSACTION_EXPORT_DICT_KEYS, extrasaction='ignore')
    export_writer.writeheader()
    for line in dicts:
      out = line.copy()
      out['UTC_Time'] = line['UTC_Time'].astimezone(tz=datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
      export_writer.writerow(line)


def binance_transfers_between_spot_and_futures_to_generic_transactions(binance_dicts, spot_wallet_id, usdm_futures_wallet_id):
  # Watch for duplication of transfers between wallets. spot and futures both get a transfer transaction
  spot_dicts = []
  futures_dicts = []
  for d in binance_dicts:
    if d['Account'] == 'Spot':
      spot_dicts.append(d)
    elif d['Account'] == 'USD-M Futures':
      futures_dicts.append(d)
  if len(spot_dicts) != len(futures_dicts):
    raise Exception("Unmatchable spot/futures transfers")
  spot_dicts.sort(key=lambda x: x['UTC_Time'])
  futures_dicts.sort(key=lambda x: x['UTC_Time'])
  transactions = []
  for spot, futures in zip(spot_dicts, futures_dicts):
    if not (abs(spot['Asset']) == abs(futures['Asset'])):
      print(spot)
      print(futures)
      raise Exception("Transfer from spot to futures does not match")
    if spot['Asset'].value < decimal.Decimal('0'):
      sent = abs(spot['Asset'])
      received = abs(futures['Asset'])
      net_worth = get_EUR_price_for_coin(futures['UTC_Time'], sent.coin, sent.value)
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.Transfer,
        UTC_Time=futures['UTC_Time'],
        source_transaction_note="",
        source_transaction_id="",
        source_time_string=tz_aware_to_unknown_tz_isoformat(futures['UTC_Time']),
        remark="Binance transfer from spot to usd-margin futures",
        sent=sent,
        sent_net_worth=net_worth,
        sent_wallet_id=spot_wallet_id,
        received=received,
        received_net_worth=net_worth,
        received_wallet_id=usdm_futures_wallet_id,
      )
      transactions.append(transaction)
    else:
      sent = abs(futures['Asset'])
      received = abs(spot['Asset'])
      net_worth = get_EUR_price_for_coin(spot['UTC_Time'], sent.coin, sent.value)
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.Transfer,
        UTC_Time=spot['UTC_Time'],
        source_transaction_note="",
        source_transaction_id="",
        source_time_string=tz_aware_to_unknown_tz_isoformat(spot['UTC_Time']),
        remark="Binance transfer from usd-margin futures to spot",
        sent=sent,
        sent_net_worth=net_worth,
        sent_wallet_id=usdm_futures_wallet_id,
        received=received,
        received_net_worth=net_worth,
        received_wallet_id=spot_wallet_id,
      )
      transactions.append(transaction)
  return transactions


def binance_transfers_between_spot_and_funding_to_generic_transactions(binance_dicts, spot_wallet_id, funding_wallet_id):
  # Watch for duplication of transfers between wallets. spot and futures both get a transfer transaction
  spot_dicts = []
  funding_dicts = []
  for d in binance_dicts:
    if d['Account'] == 'Spot':
      spot_dicts.append(d)
    elif d['Account'] == 'Funding':
      funding_dicts.append(d)
  if len(spot_dicts) != len(funding_dicts):
    raise Exception("Unmatchable spot/funding transfers")
  spot_dicts.sort(key=lambda x: x['UTC_Time'])
  funding_dicts.sort(key=lambda x: x['UTC_Time'])
  transactions = []
  for spot, funding in zip(spot_dicts, funding_dicts):
    if not (abs(spot['Asset']) == abs(funding['Asset'])):
      print(spot)
      print(funding)
      raise Exception("Transfer from spot to funding does not match")
    if spot['Asset'].value < decimal.Decimal('0'):
      sent = abs(spot['Asset'])
      received = abs(funding['Asset'])
      net_worth = get_EUR_price_for_coin(funding['UTC_Time'], sent.coin, sent.value)
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.Transfer,
        UTC_Time=funding['UTC_Time'],
        source_transaction_note="",
        source_transaction_id="",
        source_time_string=tz_aware_to_unknown_tz_isoformat(funding['UTC_Time']),
        remark="Binance transfer from spot to funding",
        sent=sent,
        sent_net_worth=net_worth,
        sent_wallet_id=spot_wallet_id,
        received=received,
        received_net_worth=net_worth,
        received_wallet_id=funding_wallet_id,
      )
      transactions.append(transaction)
    else:
      sent = abs(funding['Asset'])
      received = abs(spot['Asset'])
      net_worth = get_EUR_price_for_coin(spot['UTC_Time'], sent.coin, sent.value)
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.Transfer,
        UTC_Time=spot['UTC_Time'],
        source_transaction_note="",
        source_transaction_id="",
        source_time_string=tz_aware_to_unknown_tz_isoformat(spot['UTC_Time']),
        remark="Binance transfer from funding to spot",
        sent=sent,
        sent_net_worth=net_worth,
        sent_wallet_id=funding_wallet_id,
        received=received,
        received_net_worth=net_worth,
        received_wallet_id=spot_wallet_id,
      )
      transactions.append(transaction)
  return transactions


def binance_futures_fees_into_generic_transactions(binance_dicts, futures_wallet_id):
  binance_dicts = sorted(binance_dicts, key= lambda x: x['UTC_Time'])
  transactions = []
  for d in binance_dicts:
    # may be positive or negative for some reason
    if d['Asset'].value > decimal.Decimal('0'):
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.FuturesOtherProfit,
        UTC_Time=d['UTC_Time'],
        source_time_string=tz_aware_to_unknown_tz_isoformat(d['UTC_Time']),
        source_transaction_id=d['Remark'],
        source_transaction_note=d['Operation'],
        remark="Binance futures fee, positive",
        received=abs(d['Asset']),
        received_net_worth=get_EUR_price_for_coin(d['UTC_Time'], d['Asset'].coin, abs(d['Asset']).value),
        received_wallet_id=futures_wallet_id,
      )
      transactions.append(transaction)
    else:
      transaction = Transaction(
        id=get_id(),
        type=TransactionType.FuturesFee,
        UTC_Time=d['UTC_Time'],
        source_time_string=tz_aware_to_unknown_tz_isoformat(d['UTC_Time']),
        source_transaction_id=d['Remark'],
        source_transaction_note=d['Operation'],
        remark="Binance futures fee",
        sent=abs(d['Asset']),
        sent_net_worth=get_EUR_price_for_coin(d['UTC_Time'], d['Asset'].coin, abs(d['Asset']).value),
        sent_wallet_id=futures_wallet_id,
      )
      transactions.append(transaction)
  return transactions


def binance_futures_PNL_into_generic_transactions(binance_dicts, futures_wallet_id):
  binance_dicts = sorted(binance_dicts, key= lambda x: x['UTC_Time'])
  profit_dicts = []
  loss_dicts = []
  for d in binance_dicts:
    if d['Asset'].value > decimal.Decimal('0'):
      profit_dicts.append(d)
    else:
      loss_dicts.append(d)
  transactions = []
  for d in profit_dicts:
    transaction = Transaction(
      id=get_id(),
      type=TransactionType.FuturesRealizedProfit,
      UTC_Time=d['UTC_Time'],
      source_time_string=tz_aware_to_unknown_tz_isoformat(d['UTC_Time']),
      source_transaction_id="",
      source_transaction_note=d['Remark'],
      remark="Binance realized futures profit",
      received=abs(d['Asset']),
      received_net_worth=get_EUR_price_for_coin(d['UTC_Time'], d['Asset'].coin, abs(d['Asset']).value),
      received_wallet_id=futures_wallet_id,
    )
    transactions.append(transaction)

  for d in loss_dicts:
    transaction = Transaction(
      id=get_id(),
      type=TransactionType.FuturesRealizedLoss,
      UTC_Time=d['UTC_Time'],
      source_time_string=tz_aware_to_unknown_tz_isoformat(d['UTC_Time']),
      source_transaction_id="",
      source_transaction_note=d['Remark'],
      remark="Binance realized futures loss",
      sent=abs(d['Asset']),
      sent_net_worth=get_EUR_price_for_coin(d['UTC_Time'], d['Asset'].coin, abs(d['Asset']).value),
      sent_wallet_id=futures_wallet_id,
    )
    transactions.append(transaction)
  return transactions


def binance_token_rebranding_to_generic_transactions(binance_wallet_id, token_rebranding_dicts ):
  transactions = []
  sents = []
  receiveds = []
  for d in sorted(token_rebranding_dicts, key= lambda x: x['UTC_Time']):
    if d['Asset'].value < decimal.Decimal('0'):
      sents.append(d)
    else:
      receiveds.append(d)

  if len(sents) != len(receiveds):
    old_receiveds = receiveds
    receiveds = list(filter(lambda x: x['Operation'] != "Distribution", receiveds))
    if len(sents) != len(receiveds):
      raise Exception("Binance token rebranding: not matchable")
    else:
      for received in list(filter(lambda x: x['Operation'] == "Distribution", old_receiveds)):
        received_asset = received['Asset']
        if received_asset.value < decimal.Decimal('0'):
          raise Exception("Not implemented: " + str(received))
        received_asset = abs(received_asset)
        transaction = Transaction(
          id=get_id(),
          type=TransactionType.Reward,
          UTC_Time=received['UTC_Time'],
          source_time_string=tz_aware_to_unknown_tz_isoformat(received['UTC_Time']),
          source_transaction_id="",
          source_transaction_note=received['Operation'] + " " + received['Remark'],
          remark="Binance token distribution",
          received=received_asset,
          received_net_worth=get_EUR_price_for_coin(received['UTC_Time'], received_asset.coin, received_asset.value),
          received_wallet_id=binance_wallet_id,
        )
        transactions.append(transaction)

  for sent, received in zip(sents, receiveds):
    sent_asset = abs(sent['Asset'])
    received_asset = abs(received['Asset'])
    transaction = Transaction(
      id=get_id(),
      type=(
        TransactionType.Rebrand 
        if sent_asset.type == AssetType.Crypto and received_asset.type == AssetType.Crypto 
        else (TransactionType.Buy 
              if sent_asset.type == AssetType.Fiat
              else TransactionType.Sell)
      ),
      UTC_Time=sent['UTC_Time'],
      source_time_string=tz_aware_to_unknown_tz_isoformat(sent['UTC_Time']),
      source_transaction_id="",
      source_transaction_note=sent['Operation'],
      remark="Binance token swap by the exchange",
      sent=sent_asset,
      sent_net_worth=get_EUR_price_for_coin(sent['UTC_Time'], sent_asset.coin, sent_asset.value),
      sent_wallet_id=binance_wallet_id,
      received=received_asset,
      received_net_worth=get_EUR_price_for_coin(received['UTC_Time'], received_asset.coin, received_asset.value),
      received_wallet_id=binance_wallet_id,
    )
    transactions.append(transaction)
  return transactions


def binance_card_spending_to_generic_transactions(binance_dicts, funding_wallet_id):
  transactions = []
  for spend in binance_dicts:
    if spend['Asset'].type == AssetType.Fiat:
      sent = abs(spend['Asset'])
      transaction = Transaction(
        id = get_id(),
        type=TransactionType.ServiceBuy,
        UTC_Time=spend['UTC_Time'],
        source_time_string=tz_aware_to_unknown_tz_isoformat(spend['UTC_Time']),
        source_transaction_id="",
        source_transaction_note=spend['Remark'],
        remark="Binance card spend fiat",
        sent=sent,
        sent_net_worth=sent,
        sent_wallet_id=funding_wallet_id
      )
      transactions.append(transaction)
    else:
      sent = abs(spend['Asset'])
      transaction = Transaction(
        id = get_id(),
        type=TransactionType.ServiceBuy,
        UTC_Time=spend['UTC_Time'],
        source_time_string=tz_aware_to_unknown_tz_isoformat(spend['UTC_Time']),
        source_transaction_id="",
        source_transaction_note=spend['Remark'],
        remark="Binance card spend crypto",
        sent=sent,
        sent_net_worth=get_EUR_price_for_coin(spend['UTC_Time'], sent.coin, sent.value),
        sent_wallet_id=funding_wallet_id
      )
      transactions.append(transaction)
  return transactions

def binance_staking_actions_to_generic_transactions(binance_spot_wallet_id, binance_dicts):
  sents = []
  receiveds = []
  for d in binance_dicts:
    if d['Asset'].value < decimal.Decimal('0'):
      sents.append(d)
    else:
      receiveds.append(d)
  sents.sort(key=lambda x: (x['Asset'].coin, abs(x['Asset'].value)))
  receiveds.sort(key=lambda x: (x['Asset'].coin, abs(x['Asset'].value)))
  transactions = []
  if len(sents) != len(receiveds):
    raise Exception(f"Not matchable staking purchases/redemptions: {str(len(sents))} != {str(len(receiveds))}")
  for sent_tr, received_tr in zip(sents, receiveds):
    sent = abs(sent_tr['Asset'])
    received = abs(received_tr['Asset'])
    if sent == received:
      # was taken out as planned
      continue
    if sent.coin != received.coin:
      raise Exception(f"Not matchable staking purchases/redemptions: sent={str(sent)} != received={str(received)}")
    if sent.value < received.value:
      raise Exception(f"Not matchable staking purchases/redemptions: sent={str(sent)} < recieved={str(received)}")
    # was taken out early and is reduced by earned rewards amount
    reversal = sent-received
    reversal_net_worth = get_EUR_price_for_coin(received_tr['UTC_Time'], reversal.coin, reversal.value)
    transaction = Transaction(
      id=get_id(),
      type=TransactionType.RewardReversal,
      UTC_Time=received_tr['UTC_Time'],
      source_time_string=tz_aware_to_unknown_tz_isoformat(received_tr['UTC_Time']),
      source_transaction_id="",
      source_transaction_note=received_tr['Operation'],
      remark="Binance early staking termination - rewards taken from value",
      sent= reversal,
      sent_net_worth=reversal_net_worth,
      sent_wallet_id=binance_spot_wallet_id,
    )
    transactions.append(transaction)
  return transactions


def extract_all_from_binance_export_file( typed_parts = init_binance_export_typed_parts(), binance_spot_id = "binance_spot", binance_usd_m_futures_id = "binance_usd_m_futures", fiat_wallet_id="fiat_wallet", binance_funding_wallet_id = "binance_funding"):
  binance_v0_transactions = binance_trade_v0_to_generic_transactions(typed_parts['binance_trade_v0'], binance_spot_id)
  binance_v1_transactions = binance_trade_v1_to_generic_transactions(typed_parts['binance_trade_v1'], binance_spot_id)
  binance_deposit_transactions = binance_deposits_and_deposit_buys_to_generic_transactions(typed_parts['binance_deposits_and_deposit_buys'], typed_parts['binance_deposit_buys_by_transaction_id'], binance_spot_id, fiat_wallet_id)
  binance_withdraw_transactions = binance_withdraws_to_generic_transactions(typed_parts['binance_withdraws'], binance_spot_id, fiat_wallet_id)
  binance_fiat_buy_crypto_transactions = binance_fiat_buy_crypto_to_generic_transactions(binance_spot_id, typed_parts['binance_fiat_buy_crypto'])

  bnb_small_assets_exchange_transactions = bnb_small_assets_exchange_to_generic_transactions(typed_parts['bnb_small_assets_exchange_lines'], binance_spot_id)
  binance_convert_transactions = binance_convert_to_generic_transactions(typed_parts['binance_convert'], binance_spot_id)

  bnb_vault_rewards_transactions = binance_reward_types_to_generic_transactions("BNB Vault rewards", TransactionType.Reward, binance_spot_id, typed_parts['bnb_vault_rewards'])
  launchpool_earnings_transaction = binance_reward_types_to_generic_transactions("Launchpool earnings", TransactionType.Reward, binance_spot_id, typed_parts['launchpool_earnings'])

  # needed for possible early redemptions, where you might lose some crypto amount
  staking_transactions = binance_staking_actions_to_generic_transactions(binance_spot_id, typed_parts['staking_purchase/redemption'])
  staking_rewards_transactions = binance_reward_types_to_generic_transactions("Staking rewards", TransactionType.Reward, binance_spot_id, typed_parts['staking_rewards'])
  simple_earn_flexible_transactions = binance_reward_types_to_generic_transactions("Simple earn flexible", TransactionType.Reward, binance_spot_id, typed_parts['simple_earn_flexible'])
  simple_earn_locked_transactions = binance_reward_types_to_generic_transactions("Simple earn locked", TransactionType.Reward, binance_spot_id, typed_parts['simple_earn_locked'])

  cash_voucher_transactions = binance_reward_types_to_generic_transactions("Cash voucher distribution", TransactionType.Reward, binance_spot_id, typed_parts['cash_voucher_distribution'])
  cashback_voucher_transactions = binance_reward_types_to_generic_transactions("Cashback voucher", TransactionType.Reward, binance_spot_id, typed_parts['cashback_voucher'])
  commission_rebate_transactions = binance_reward_types_to_generic_transactions("Commission rebate", TransactionType.Rebate, binance_spot_id, typed_parts['commission_rebate'])

  # binance_reward_types_to_crypto_com_generic_wallet("Launchpad token distribution", TransactionType.Airdrop, binance_spot_id, typed_parts['launchpad_token_distribution'])
  swap_farming_rewards_transactions = binance_reward_types_to_generic_transactions("Swap farming rewards", TransactionType.Reward, binance_spot_id, typed_parts['swap_farming_rewards'])
  airdrop_transactions = binance_reward_types_to_generic_transactions("Airdrop assets", TransactionType.Airdrop, binance_spot_id, typed_parts['binance_airdrop_assets'])
  token_rebranding_transactions = binance_token_rebranding_to_generic_transactions(binance_spot_id, typed_parts['binance_token_rebranding'])

  liquid_swap_transactions = binance_liquid_swap_staking_history_to_generic_transactions(typed_parts['binance_liquid_swap_staking_transactions'], typed_parts['binance_liquid_swap_staking_history'], binance_spot_id)

  binance_spot_funding_transfer_transactions = binance_transfers_between_spot_and_funding_to_generic_transactions( typed_parts['transfer_spot/funding'], binance_spot_id, binance_funding_wallet_id)
  binance_card_spend_transactions = binance_card_spending_to_generic_transactions(typed_parts['binance_card_spending'], binance_funding_wallet_id)
  binance_card_cashback = binance_reward_types_to_generic_transactions("Binance card cashback", TransactionType.Reward, binance_funding_wallet_id, typed_parts['binance_card_cashback'])
  binance_funding_crypto_box_transactions = binance_reward_types_to_generic_transactions("Binance crypto box", TransactionType.Reward, binance_funding_wallet_id, typed_parts['funding_crypto_box'])
  binance_funding_convert = binance_convert_to_generic_transactions(typed_parts['funding_binance_convert'], binance_funding_wallet_id)

  binance_futures_convert_transactions = binance_futures_asset_convert_to_generic_transactions(typed_parts['futures_asset_conversion'], binance_usd_m_futures_id)
  binance_spot_futures_transfer_transactions = binance_transfers_between_spot_and_futures_to_generic_transactions( typed_parts['transfer_spot/futures'], binance_spot_id, binance_usd_m_futures_id)
  binance_futures_PNL_transactions = binance_futures_PNL_into_generic_transactions( typed_parts['futures_realized_profit_and_loss'], binance_usd_m_futures_id)
  binance_fee_PNL_transactions = binance_futures_fees_into_generic_transactions( typed_parts['futures_fees'], binance_usd_m_futures_id)

  futures_referrer_rebate_transactions = binance_reward_types_to_generic_transactions("Futures referrer rebates", TransactionType.Rebate, binance_usd_m_futures_id, typed_parts['futures_referrer_rebates'])

  return [
    *binance_v0_transactions,
    *binance_v1_transactions,
    *binance_deposit_transactions,
    *binance_withdraw_transactions,
    *binance_fiat_buy_crypto_transactions,
    *bnb_small_assets_exchange_transactions,
    *binance_convert_transactions,
    *bnb_vault_rewards_transactions,
    *launchpool_earnings_transaction,
    *staking_transactions,
    *staking_rewards_transactions,
    *simple_earn_flexible_transactions,
    *simple_earn_locked_transactions,
    *cash_voucher_transactions,
    *cashback_voucher_transactions,
    *commission_rebate_transactions,
    *swap_farming_rewards_transactions,
    *airdrop_transactions,
    *token_rebranding_transactions,
    *liquid_swap_transactions,

    *binance_spot_funding_transfer_transactions,
    *binance_card_spend_transactions,
    *binance_card_cashback,
    *binance_funding_convert,
    *binance_funding_crypto_box_transactions,

    *binance_futures_convert_transactions,
    *binance_spot_futures_transfer_transactions,
    *binance_futures_PNL_transactions,
    *binance_fee_PNL_transactions,
    *futures_referrer_rebate_transactions,
  ]