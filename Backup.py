# Backup.py

# ===============================
# Imports and Authentication
# ===============================

import ee
import geemap
import webbrowser
import os

def save_and_open_map(map_obj, filename, open_browser=True):
    """Save a geemap Map to an HTML file and open it in the default browser."""
    out = os.path.abspath(filename)
    map_obj.to_html(out)
    print(f"Map saved to {out}")
    if open_browser:
        webbrowser.open('file://' + out)


ee.Authenticate()
ee.Initialize(project='Project_ID') # Project ID
print("Earth Engine Initialized")

# ===============================
# Selected Flood-Affected Districts
# ===============================

district_names = [
    'Feni',
    'Comilla',          # GAUL spelling
    'Chittagong',       # GAUL spelling
    'Khagrachhari',
    'Noakhali',
    'Moulvibazar',
    'Habiganj',
    'Brahmanbaria',
    'Sylhet',
    'Lakshmipur',
    "Cox's Bazar"
]

# ===============================
# Load Bangladesh District Boundaries (GAUL Level 2)
# ===============================

districts = (
    ee.FeatureCollection("FAO/GAUL/2015/level2")
    .filter(ee.Filter.eq('ADM0_NAME', 'Bangladesh'))
    .filter(ee.Filter.inList('ADM2_NAME', district_names))
)

print("Number of selected districts:", districts.size().getInfo())

# ===============================
# Visualization Map
# ===============================

# Selected Districts
Map1 = geemap.Map(center=[23.5, 91.5], zoom=7)
Map1.addLayer(districts, {}, "Selected Districts")
#Map1

# ===============================
# Flood Event Dates (2024)
# ===============================

pre_flood_start  = "2024-08-05"
pre_flood_end    = "2024-08-15"

post_flood_start = "2024-08-21"
post_flood_end   = "2024-09-29"

# ===============================
# Load Sentinel-1 SAR Data
# ===============================

sentinel1 = (
    ee.ImageCollection('COPERNICUS/S1_GRD')
    .filterBounds(districts)
    .filter(ee.Filter.eq('instrumentMode', 'IW'))
    .filter(ee.Filter.listContains('transmitterReceiverPolarisation', 'VV'))
    .filter(ee.Filter.eq('orbitProperties_pass', 'DESCENDING'))
    .select('VV')
)

# ===============================
# Pre & Post Flood Composites
# ===============================

pre_flood_sar = sentinel1.filterDate(pre_flood_start, pre_flood_end).median()
post_flood_sar = sentinel1.filterDate(post_flood_start, post_flood_end).median()

# ===============================
# SAR Difference Pre vs post flood
# ===============================

sar_diff = post_flood_sar.subtract(pre_flood_sar).clip(districts)

Map1 = geemap.Map(center=[23.5, 91.5], zoom=7)
Map1.addLayer(
    sar_diff,
    {'min': -10, 'max': 5, 'palette': ['blue', 'white', 'red']},
    'SAR Difference'
)
#Map1

# ===============================
# Flood Mask from SAR with permanent water
# ===============================

sar_flood = sar_diff.lt(-2.0).selfMask()

Map1 = geemap.Map(center=[23.5, 91.5], zoom=7)
Map1.addLayer(sar_flood, {'palette': ['blue']}, 'Initial Flood Mask')
#Map1

# ===============================
# Remove Permanent Water (JRC)
# ===============================

jrc = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select('occurrence')
permanent_water = jrc.gt(90)

sar_flood_clean = sar_flood.where(permanent_water, 0).selfMask()

Map1 = geemap.Map(center=[23.5, 91.5], zoom=7)
Map1.addLayer(sar_flood_clean, {'palette': ['red']}, 'Flood (No Permanent Water)')
Map1

save_and_open_map(Map1, 'map_flooded_farmland.html')    
# ===============================
# Vectorize Flood Extent
# ===============================

flood_vector = sar_flood_clean.reduceToVectors(
    geometry=districts.geometry(),
    scale=10,
    geometryType='polygon',
    eightConnected=False,
    labelProperty='flood',
    maxPixels=1e13
)

flood_vector_simple = flood_vector.map(
    lambda f: f.simplify(maxError=30)
)

# ===============================
# Load WorldPop Population
# ===============================

worldpop = (
    ee.ImageCollection("WorldPop/GP/100m/pop")
    .filterBounds(districts)
    .filterDate("2020-01-01", "2021-12-31")
    .mean()
)

# ===============================
# Affected Population Calculation
# ===============================

flood_binary = sar_flood_clean.gt(0)
affected_population = worldpop.multiply(flood_binary)

pop_stats = affected_population.reduceRegion(
    reducer=ee.Reducer.sum(),
    geometry=districts.geometry(),
    scale=100,
    maxPixels=1e13
)

print("Affected population (selected districts):")
print(pop_stats.getInfo())

# ===============================
# Visualization
# ===============================

Map1 = geemap.Map(center=[23.5, 91.5], zoom=7)
Map1.addLayer(
    affected_population,
    {'min': 0, 'max': 500, 'palette': ['#90baaf', 'red']},
    'Affected Population'
)
Map1.addLayer(districts, {}, "District Boundary")

# Save and open the map in the default browser (useful when running as a script/terminal)
save_and_open_map(Map1, 'map_affected_population.html')

# ===============================
# Flooded Pixel Count
# ===============================

affected_pixel_count = affected_population.reduceRegion(
    reducer=ee.Reducer.count(),
    geometry=districts.geometry(),
    scale=100,
    maxPixels=1e13
)

print("Flooded population pixels:")
print(affected_pixel_count.getInfo())

# ===============================
# Load Cropland/Farmland Data
# ===============================

# Option 1: ESA WorldCover (10m resolution, most recent)
worldcover = (
    ee.ImageCollection("ESA/WorldCover/v200")
    .first()
    .clip(districts)
)

# Cropland is class 40 in ESA WorldCover
cropland_mask = worldcover.eq(40)

# ===============================
# Calculate Flooded Farmland (per district)
# ===============================

# Multiply flood mask by cropland mask to get flooded farmland
flooded_farmland = flood_binary.multiply(cropland_mask).selfMask()

print("\n=== FLOODED FARMLAND STATISTICS (per district) ===")
# Iterate over each district to avoid large-region timeouts
district_list = districts.toList(districts.size())
total_area_sqm = 0
total_pixels = 0

district_flood_stats = []
for idx in range(district_list.size().getInfo()):
    feat = ee.Feature(district_list.get(idx))
    name = feat.get('ADM2_NAME').getInfo()
    geom = feat.geometry()
    try:
        stats = flooded_farmland.multiply(ee.Image.pixelArea()).reduceRegion(
            reducer=ee.Reducer.sum(),
            geometry=geom,
            scale=10,
            maxPixels=1e13
        )
        stats_dict = stats.getInfo() or {}
        flooded_area_sqm = stats_dict.get('VV', 0) or 0
    except Exception as e:
        print(f"Error computing flooded area for {name}: {e}")
        flooded_area_sqm = 0

    flooded_area_sqkm = flooded_area_sqm / 1e6
    flooded_area_hectares = flooded_area_sqm / 1e4

    try:
        pixel_stats = flooded_farmland.reduceRegion(
            reducer=ee.Reducer.count(),
            geometry=geom,
            scale=10,
            maxPixels=1e13
        )
        pixel_stats_dict = pixel_stats.getInfo() or {}
        pixel_count = pixel_stats_dict.get('VV', 0) or 0
    except Exception as e:
        print(f"Error computing pixel count for {name}: {e}")
        pixel_count = 0

    print(f"{name}: {flooded_area_sqkm:.4f} sq km ({flooded_area_hectares:.2f} ha), pixels: {pixel_count}")

    district_flood_stats.append({
        'name': name,
        'area_sqm': flooded_area_sqm,
        'area_sqkm': flooded_area_sqkm,
        'area_hectares': flooded_area_hectares,
        'pixels': pixel_count
    })

    total_area_sqm += flooded_area_sqm
    total_pixels += pixel_count

# Totals across selected districts
total_area_sqkm = total_area_sqm / 1e6
total_area_hectares = total_area_sqm / 1e4
print("\n=== TOTALS ===")
print(f"Total flooded farmland: {total_area_sqkm:.2f} sq km")
print(f"Total flooded farmland: {total_area_hectares:.2f} hectares")
print(f"Total flooded farmland pixel count: {total_pixels}")

# Compute district areas and flooded fractions
for item in district_flood_stats:
    try:
        fea = districts.filter(ee.Filter.eq('ADM2_NAME', item['name'])).first()
        district_area_sqm = fea.geometry().area().getInfo()
    except Exception as e:
        print(f"Warning: could not get area for {item['name']}: {e}")
        district_area_sqm = None
    item['district_area_sqm'] = district_area_sqm
    item['district_area_sqkm'] = district_area_sqm / 1e6 if district_area_sqm else None
    if district_area_sqm and district_area_sqm > 0:
        item['flooded_fraction'] = item['area_sqm'] / district_area_sqm
    else:
        item['flooded_fraction'] = 0.0

# Road lengths (Total Main Roads in km) from user-provided table
roads_km = {
    'Feni': 296,
    'Comilla': 723,
    'Chittagong': 956,
    'Khagrachhari': 389,
    'Noakhali': 372,
    'Moulvibazar': 264,
    'Habiganj': 324,
    'Brahmanbaria': 289,
    'Sylhet': 554,
    'Lakshmipur': 306,
    "Cox's Bazar": 539
}

print("\n=== Estimated Damaged Road Lengths (proportional to flooded area) ===")
total_damaged_km = 0.0
for item in district_flood_stats:
    name = item['name']
    fraction = float(item.get('flooded_fraction', 0.0) or 0.0)
    total_roads = roads_km.get(name, 0)
    damaged_km = fraction * total_roads
    print(f"{name}: total_roads={total_roads} km, flooded_fraction={fraction:.4f}, damaged_estimate={damaged_km:.2f} km")
    item['damaged_roads_km'] = damaged_km
    total_damaged_km += damaged_km

print(f"\nTotal estimated damaged roads (km): {total_damaged_km:.2f} km")

# ===============================
# Compute counts of colleges, madrashas, and other institutes (numbers only)
# ===============================
try:
    import pandas as pd
    csv_path = 'School_And_College_BD.csv'
    # Use latin1 encoding fallback to avoid read errors
    df = pd.read_csv(csv_path, dtype=str, encoding='latin1', low_memory=False)
    # Normalize district names
    if 'DISTRICT' in df.columns:
        df['DISTRICT_norm'] = df['DISTRICT'].str.strip().str.lower()
    else:
        df['DISTRICT_norm'] = ''

    # Normalize institute type
    if 'INSTITUTE_TYPE' in df.columns:
        df['TYPE_norm'] = df['INSTITUTE_TYPE'].str.strip().str.lower()
    else:
        df['TYPE_norm'] = ''

    # Masks for categories
    is_college = df['TYPE_norm'].str.contains('college', na=False)
    is_madrasha = df['TYPE_norm'].str.contains('madrash|madrasa|madrasha', na=False)
    # Treat "school and college" as college
    school_and_college = df['TYPE_norm'].str.contains('school and college', na=False)
    is_college = is_college | school_and_college

    is_school = df['TYPE_norm'].str.contains('school', na=False)
    # Other institutes: not school, not college, not madrasha, and non-empty type
    is_other = (~is_school) & (~is_college) & (~is_madrasha) & (df['TYPE_norm'] != '')

    df_col = df[is_college]
    df_mad = df[is_madrasha]
    df_other = df[is_other]

    # Limit to our selected districts and count
    districts_norm = [d.lower() for d in district_names]
    counts_col = df_col[df_col['DISTRICT_norm'].isin(districts_norm)].groupby('DISTRICT_norm').size().to_dict()
    counts_mad = df_mad[df_mad['DISTRICT_norm'].isin(districts_norm)].groupby('DISTRICT_norm').size().to_dict()
    counts_other = df_other[df_other['DISTRICT_norm'].isin(districts_norm)].groupby('DISTRICT_norm').size().to_dict()

    print("\n=== Institution counts (per district) ===")
    total_col = total_mad = total_other = 0
    for item in district_flood_stats:
        name = item['name']
        n = name.lower()
        c = int(counts_col.get(n, 0))
        m = int(counts_mad.get(n, 0))
        o = int(counts_other.get(n, 0))
        print(f"{name}: colleges={c}, madrashas={m}, other_institutes={o}")
        total_col += c
        total_mad += m
        total_other += o

    print(f"Total colleges: {total_col}")
    print(f"Total madrashas: {total_mad}")
    print(f"Total other institutes: {total_other}")
except Exception as e:
    print(f"Error computing institution counts: {e}")

# Total estimated damaged institutes (proportional to flooded area)
print(f"total Estimated damaged Educational institutes: {total_col + total_mad + total_other}")

# ===============================
# Visualization of Flooded Farmland
# ===============================

Map2 = geemap.Map(center=[23.5, 91.5], zoom=7)
Map2.addLayer(cropland_mask.selfMask(), {'palette': ['yellow']}, 'All Cropland')
Map2.addLayer(flooded_farmland, {'palette': ['red']}, 'Flooded Farmland')
Map2.addLayer(districts, {}, "District Boundary")

# Save and open the map in the default browser (useful when running as a script/terminal)
save_and_open_map(Map2, 'map_flooded_farmland.html')
# ===============================


# ==============================
# Roads
# ===============================

