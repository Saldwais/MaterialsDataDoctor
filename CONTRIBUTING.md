# Contributing

1. Open an issue describing the measurement record shape and the precise failure
   or missing feature. If you share data, use a minimal **synthetic** example
   with no real sample/customer/operator identifiers.
2. Keep the reference validator dependency-free and offline. A unit must have
   an explicit dimension and documented conversion; never guess units or
   replace missing observations with zeros.
3. Add unit or CLI tests that fail before the change, including malformed data
   and a positive case. Run `python -m unittest discover -s tests -v`.
4. Explain any change to acceptance rules, output schemas, precision, or warning
   thresholds. A warning is for review, not a physical quality specification.
5. Submit a focused pull request. Do not include unpublished research data,
   proprietary instrument exports, model credentials, or unrelated artifacts.
