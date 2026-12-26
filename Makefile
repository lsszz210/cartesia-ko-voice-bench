PYTHON ?= python3

.PHONY: validate scan test offline list clean

validate:
	$(PYTHON) -m bench validate

scan:
	$(PYTHON) scripts/scan_secrets.py .

test:
	$(PYTHON) -m unittest discover -s tests -v

offline:
	$(PYTHON) -m bench run --mode offline --out-dir reports/offline-demo

list:
	$(PYTHON) -m bench list

clean:
	rm -rf reports out __pycache__ */__pycache__ *.egg-info
