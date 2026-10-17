import sys
sys.path.insert(0, r"C:\Users\NSDAA\CRYPTO\.cache\review\T8\work\audit")
import mutate
PM = mutate.PM
MUT = [
 ("T01 taker volumes swapped", PM, '            taker_buy_volume=_decimal(row[9], f"{where}.takerBuyBase"),\n            taker_buy_quote_volume=_decimal(row[10], f"{where}.takerBuyQuote"),', '            taker_buy_volume=_decimal(row[10], f"{where}.takerBuyBase"),\n            taker_buy_quote_volume=_decimal(row[9], f"{where}.takerBuyQuote"),'),
 ("T02 trades from closeTime slot", PM, 'trades=_integer(row[8], f"{where}.trades"),', 'trades=_integer(row[6], f"{where}.trades"),'),
 ("T03 volume from quote slot", PM, 'volume=_decimal(row[5], f"{where}.volume"),', 'volume=_decimal(row[7], f"{where}.volume"),'),
 ("T04 depth id from E", PM, 'last_update_id=_field_integer(obj, "lastUpdateId", "depth"),', 'last_update_id=_field_integer(obj, "E", "depth"),'),
 ("T05 open/close swapped", PM, 'open=_decimal(row[1], f"{where}.open"),', 'open=_decimal(row[4], f"{where}.open"),'),
]
if __name__ == "__main__":
    mutate.MUTANTS = MUT
    mutate.main(sys.argv[1:] or None)
