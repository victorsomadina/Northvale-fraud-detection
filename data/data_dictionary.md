# Northvale Card Services: Data Dictionary

Anonymised extracts taken on **5 October 2026**. They cover a sample of 7,500 cardholders and their card transactions from **1 January to 30 September 2026**. All data is synthetic and every name and ID is fictional.

The extracts are raw exports from operational systems. **Expect data-quality problems.** Profile the data before you trust it, and log every cleaning decision you make.

| File | Rows (approx.) | One row per | Key |
| --- | --- | --- | --- |
| Transactions.csv | 256,000 | card transaction | `transaction_id` |
| Fraud_Labels.csv | 254,000 | transaction | `transaction_id` |
| Cardholder_Master.csv | 7,500 | card | `card_id` |
| Merchant_Master.csv | 1,260 | merchant or ATM | `merchant_id` |
| Device_Log.csv | 16,400 | device used on a card | `device_id` + `card_id` |
| Current_Rule_Alerts.csv | 8,800 | rule fired on a transaction | `alert_id` |

## Transactions.csv

| Column | Type | Description |
| --- | --- | --- |
| transaction_id | text | Unique transaction reference. |
| card_id | text | The card used. Joins to Cardholder_Master. |
| merchant_id | text | The merchant or ATM. Joins to Merchant_Master. |
| transaction_datetime | datetime | Local UK time of authorisation. |
| amount_gbp | decimal | Amount in pounds sterling. Negative values are refunds. |
| currency_code | text | Currency the merchant charged in. Foreign amounts are already converted into `amount_gbp`. |
| channel | text | Chip & PIN, Contactless, Online, ATM or Magstripe fallback (the card was swiped because the chip could not be read). |
| device_id | text | Device used for online payments. Blank for in-store and ATM. Joins to Device_Log with `card_id`. |
| ip_country | text | Country of the IP address for online payments. Blank otherwise. |
| transaction_country | text | Country of the merchant or ATM. |

## Fraud_Labels.csv

| Column | Type | Description |
| --- | --- | --- |
| transaction_id | text | Joins to Transactions. |
| is_fraud | 0/1 | 1 = confirmed fraud **as known on 5 Oct 2026**. Customers report fraud days or weeks after it happens. |
| fraud_type | text | Fraud category recorded by the fraud team. Blank for genuine transactions. |
| fraud_reported_date | date | Date the customer or bank reported the fraud. |
| chargeback_status | text | Outcome of the dispute or refund process. |

## Cardholder_Master.csv

| Column | Type | Description |
| --- | --- | --- |
| customer_id | text | Anonymised customer reference. |
| card_id | text | Card reference. |
| card_type | text | Standard debit, Premium debit or Rewards credit. |
| account_open_date | date | Date the customer's account was opened. |
| card_issue_date | date | Date the current card was issued (new account or replacement card). |
| age_band | text | Cardholder age group. |
| home_region | text | UK region of the cardholder's address. |
| credit_limit_gbp | integer | Credit limit. Credit cards only. |

## Merchant_Master.csv

| Column | Type | Description |
| --- | --- | --- |
| merchant_id | text | Merchant or ATM reference. |
| merchant_name | text | Fictional trading name. |
| merchant_category | text | Business category. |
| mcc | text | Merchant Category Code, a standard 4-digit industry code. |
| merchant_country | text | Country where the merchant is registered. |
| merchant_type | text | In-store, Online or Both. |

## Device_Log.csv

| Column | Type | Description |
| --- | --- | --- |
| device_id | text | Device fingerprint reference. One device can appear on more than one card. |
| card_id | text | Card the device was used with. |
| first_seen_datetime | datetime | First time this device was used with this card. |
| device_type | text | Mobile, Desktop or Tablet. |
| operating_system | text | Device operating system. |
| device_status | text | Active or Blocked. |
| blocked_date | date | Date the fraud team blocked the device. |

## Current_Rule_Alerts.csv

| Column | Type | Description |
| --- | --- | --- |
| alert_id | text | Alert reference. |
| transaction_id | text | Transaction that triggered the alert. A transaction can trigger several rules. |
| rule_id | text | R01 to R07. |
| rule_name | text | Plain-English description of the rule. |
| alert_datetime | datetime | When the alert was raised. |
| analyst_id | text | Fraud analyst who reviewed the alert. Blank if not reviewed. |
| analyst_decision | text | Confirmed fraud, Genuine - released, or Not reviewed. |

## Questions to ask yourself

- Which columns would actually be known **at the moment the payment is authorised**? Only those can be used to predict fraud.
- Are the most recent weeks' labels complete?
- What does 99% accuracy mean when only about 0.6% of transactions are fraud?
