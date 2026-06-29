# Crypto tax report

A program to calculate Finnish taxes for crypto transactions coming from multiple exchanges. 
The program uses lot-based FIFO for the tax calculation.

There is example usage in `extract_transactions_for_taxes.py`. 

Binance price history data is used for most of the asset EUR value retrievals if EUR value is not available.

This has mostly historical value as the exchanges are required to report to the Finnish tax administration about
transactions done on their platform from the beginning of 2026.
