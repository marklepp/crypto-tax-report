import datetime
import decimal
import zipfile
import pathlib
import os
import json
import io
import codecs

from libs.generic_transactions import GLOBAL_FIAT_SYMBOLS, FiatAsset, Transaction


def isoformat_to_tz_aware(isoformat:str):
  dt = datetime.datetime.fromisoformat(isoformat.replace('Z', '+00:00'))

  if dt.tzinfo == None or dt.tzinfo.utcoffset(dt) == None:
    dt = dt.replace(tzinfo=datetime.timezone.utc)
  return dt


def tz_aware_to_unknown_tz_isoformat(tz_aware_datetime: datetime.datetime):
  dt = tz_aware_datetime.replace(tzinfo=None)
  return dt.isoformat(sep=" ",timespec="seconds")


def coinbaseformat_to_tz_aware(coinbaseTimestamp:str):
  dt = datetime.datetime.strptime(coinbaseTimestamp, '%Y-%m-%d %H:%M:%S UTC')

  if dt.tzinfo == None or dt.tzinfo.utcoffset(dt) == None:
    dt = dt.replace(tzinfo=datetime.timezone.utc)
  return dt


def parse_prefixed_fiat_str(fiat_str):
  for fiatname, symbol in GLOBAL_FIAT_SYMBOLS.items():
    if fiat_str.startswith(symbol):
      return FiatAsset(fiatname, decimal.Decimal(fiat_str[len(symbol):]))
  raise Exception("Not a valid prefixed fiat string format: " + fiat_str)


def unzip_to_directory(zip_file, directory):
  pathlib.Path(directory).mkdir(parents=True, exist_ok=True)
  with zipfile.ZipFile(zip_file, 'r') as zipobj:
    zipobj.extractall(directory)

def zip(filepath, zip_path):
  pathlib.Path(os.path.dirname(zip_path)).mkdir(parents=True, exist_ok=True)
  with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as zipobj:
    zipobj.write(filepath, os.path.basename(filepath))

def zip_single_json(json_object, zip_path):
  pathlib.Path(os.path.dirname(zip_path)).mkdir(parents=True, exist_ok=True)
  with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as zipobj:
    fileinfo = zipfile.ZipInfo(
      filename=os.path.splitext(os.path.basename(zip_path))[0] + ".json",
      date_time=datetime.datetime.now().timetuple()[0:6]
    )
    fileinfo.compress_type = zipobj.compression
    with zipobj.open(fileinfo, "w", force_zip64=True) as json_file:
      json.dump(json_object, codecs.getwriter(encoding="utf8")(json_file), ensure_ascii=False, indent=2)

def read_single_json_zip_content(zip_path):
  jsoncontent = None
  with zipfile.ZipFile(zip_path, "r") as zipobj:
    names = zipobj.namelist()
    if len(names) != 1:
      raise Exception(f"Zip has diff than 1 file: '{zip_path}' has names: {names}")
    if os.path.splitext(names[0])[1] != ".json":
      raise Exception(f"Zip file not a json, '{zip_path}': '{names[0]}'")
    with zipobj.open(names[0], "r") as file_in_zip:
      jsoncontent = json.load(io.TextIOWrapper(file_in_zip, encoding="utf-8"))
  return jsoncontent

def file_exists_in_zip(filename, zip_path):
  try:
    with zipfile.ZipFile(zip_path, "r") as zipobj:
      zipobj.getinfo(filename) # raises a KeyError when the name is not found
      return True
  except:
    return False

def load_json_from_zip(filename, zip_path):
  jsoncontent = None
  try:
    with zipfile.ZipFile(zip_path, "r") as zipobj:
        fileinfo = zipobj.getinfo(filename) # raises a KeyError when the name is not found
        with zipobj.open(fileinfo, "r") as file_in_zip:
          jsoncontent = json.load(io.TextIOWrapper(file_in_zip, encoding="utf-8"))
  except Exception as err:
    print(err)
  return jsoncontent

def write_json_file_to_zip(json_object, filename, zip_path):
  pathlib.Path(os.path.dirname(zip_path)).mkdir(parents=True, exist_ok=True)
  with zipfile.ZipFile(zip_path, 'a', compression=zipfile.ZIP_DEFLATED) as zipobj:
    fileinfo = zipfile.ZipInfo(
      filename=filename,
      date_time=datetime.datetime.now().timetuple()[0:6]
    )
    fileinfo.compress_type = zipobj.compression
    with zipobj.open(fileinfo, "w", force_zip64=True) as json_file:
      json.dump(json_object, codecs.getwriter(encoding="utf8")(json_file), ensure_ascii=False, indent=2)


def save_transactions_to_file(transactions, json_file):
  extension = os.path.splitext(json_file)[1]
  if extension == ".zip":
    zip_single_json(list(map(lambda x: x.to_json_obj(), transactions)), json_file)
  elif extension == ".json":
    with open(json_file, "w", encoding="utf8", newline='\n') as out_file:
      json.dump(list(map(lambda x: x.to_json_obj(), transactions)), out_file, indent=2)
  else:
    raise Exception(f"Not implemented file type: '{json_file}'")


def load_transactions_from_file(json_file):
  transactions = []
  txns = []
  extension = os.path.splitext(json_file)[1]
  if extension == ".zip":
    txns = read_single_json_zip_content(json_file)
  elif extension == ".json":
    with open(json_file, "r", encoding="utf8") as in_file:
      txns = json.load(in_file)
  else:
    raise Exception(f"Not implemented file type: '{json_file}'")
  for tr in txns:
    transactions.append(Transaction.from_json_obj(tr))
  return transactions


def save_transactions_to_file_bunched(transactions, json_file):
  out = {}
  for tr in map(lambda x: x.to_json_obj(), transactions):
    for k in tr:
      out.setdefault(k,[]).append(tr[k])

  extension = os.path.splitext(json_file)[1]
  if extension == ".zip":
    zip_single_json(out, json_file)
  elif extension == ".json":
    with open(json_file, "w", encoding="utf8", newline='\n') as out_file:
      json.dump(out, out_file, indent=2)
  else:
    raise Exception(f"Not implemented file type: '{json_file}'")


def load_transactions_from_file_bunched(json_file):
  transaction_parts = {}
  extension = os.path.splitext(json_file)[1]
  if extension == ".zip":
    transaction_parts = read_single_json_zip_content(json_file)
  elif extension == ".json":
    with open(json_file, "r", encoding="utf8") as in_file:
      transaction_parts = json.load(in_file)
  else:
    raise Exception(f"Not implemented file type: '{json_file}'")
  transactions = []
  for i in range(len(transaction_parts['id'])):
    obj = {}
    for k in transaction_parts:
      obj[k] = transaction_parts[k][i]
    transactions.append(Transaction.from_json_obj(obj))
  return transactions

