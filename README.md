# UK Company Ownership Mapper

A lightweight, production-ready CLI application that maps out multi-tiered UK company ownership structures using the Companies House API and visualizes them using NetworkX and Matplotlib.

## Requirements

* Python 3.7+
* Companies House API Key

## Setup

1. Create a virtual environment and activate it:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows, use `venv\Scripts\activate`
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Export your Companies House API Key:
   ```bash
   export COMPANIES_HOUSE_API_KEY="your_api_key_here"
   ```
   *Note: If you don't export the key, the script will prompt you to enter it securely when run.*

## Usage

Run the script:

```bash
python main.py
```

You will be prompted to enter a company name or company number to search. The script will automatically search for the company, recursively fetch all officers and Persons with Significant Control (PSCs), map out corporate ownership structures, and generate a directed graph visualization.
