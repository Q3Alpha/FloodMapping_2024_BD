[comment]: # (README.md)
# Flood Analysis Web Interface

A Flask web application for analyzing flood impact using Sentinel-1 SAR data and WorldPop population data via Google Earth Engine. The UI accepts input for flood dates, country, and districts, then displays interactive maps and summary statistics.

## Features

- **Input Form**: Set flood event dates (pre-flood and post-flood periods), select country and districts
- **Automatic Analysis**: Runs the Earth Engine analysis to compute flooded areas, affected population, damaged roads, and affected institutions
- **Three Interactive Maps**:
  - Flood Mask (SAR difference, permanent water removed)
  - Affected Population overlay
  - Flooded Farmland with cropland classification
- **Summary Reports**:
  - Total flooded area (sq km, hectares)
  - Affected population estimate
  - Flooded farmland statistics per district
  - Estimated damaged road lengths
  - Estimated affected educational institutions (colleges, madrashas, other)

## Setup

### Prerequisites

- Python 3.7+
- Google Earth Engine account with API access
- Earth Engine project ID

### Installation

1. **Clone or navigate to the project folder**

2. **Create a virtual environment** (optional but recommended):
   ```bash
   python -m venv venv
   venv\Scripts\activate   # On Windows
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Authenticate with Google Earth Engine**:
   When you first run the app, you'll be prompted to authenticate:
   ```bash
   earthengine authenticate
   ```
   This opens a browser and grants the Earth Engine API access to your Google account.

5. **Set your Earth Engine project ID**:
   Edit [research_s1_wp.py](research_s1_wp.py) and update the `project` parameter in the `init_ee()` call or in the `run_analysis()` call.

## Running the App

```bash
python app.py
```

By default, the Flask server runs on `http://localhost:5000`.

1. Open your browser and go to `http://localhost:5000`
2. Fill in the form:
   - **Country**: Bangladesh (default, can be changed)
   - **Districts**: Comma-separated list of district names (default: 11 flood-affected districts)
   - **Pre-flood dates**: Period before the flood (e.g., Aug 5–15, 2024)
   - **Post-flood dates**: Period after the flood (e.g., Aug 21–Sep 29, 2024)
3. Click **Run Analysis**
4. Wait for the analysis to complete (may take several minutes depending on data availability)
5. View the results:
   - Three interactive maps
   - Summary tables with flooded areas per district
   - Institution counts
   - Road damage estimates

## Output

Results are saved in the `outputs/` folder:
- `map_flood_mask.html` – Flood extent visualization
- `map_affected_population.html` – Population impact overlay
- `map_flooded_farmland.html` – Flooded farmland with cropland mask

Maps are generated using [geemap](https://geemap.org/) and can be viewed in any web browser with interactivity (zoom, pan, layer toggles).

## CSV Data Requirements

The analysis expects a CSV file named `School_And_College_BD.csv` with columns:
- `DISTRICT`: District name
- `INSTITUTE_TYPE`: Type of institution (college, madrasha, school, etc.)

This is used to estimate affected educational institutions based on flooded area fraction.

## Future Enhancements

- Support for multiple countries/regions
- Configurable analysis parameters (SAR threshold, cropland definition, etc.)
- Export reports to PDF
- Comparison of multiple flood events
- User-customizable visualization styling

## Notes

- Earth Engine processing times depend on data availability and server load
- Analysis requires active internet connection
- Large regions or long date ranges may take longer to process

## License

[Add your license here]

## Contact

For issues or suggestions, contact [your contact info]