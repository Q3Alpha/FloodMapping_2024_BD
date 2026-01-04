# research_s1_wp.py
# ===============================
# Imports and Authentication
# ===============================

import ee
import geemap
import os
from datetime import timedelta, datetime

# Helper to save maps without opening the browser
def save_map(map_obj, filename):
    """Save a geemap Map to an HTML file (no browser open)."""
    out = os.path.abspath(filename)
    map_obj.to_html(out)
    print(f"Map saved to {out}")
    return out


def init_ee(project=None):
    """Initialize Google Earth Engine. Call once before running analysis."""
    try:
        ee.Initialize(project=project)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=project)


def run_analysis(country='Bangladesh', district_names=None,
                 pre_flood_start='2024-08-05', pre_flood_end='2024-08-15',
                 post_flood_start='2024-08-21', post_flood_end='2024-09-29',
                 output_dir='outputs', csv_path='School_And_College_BD.csv',
                 roads_km=None, project=None, verbose=True):
    """Run the flood analysis and save maps and return a result dict.

    Returns a dict with keys: maps (paths), pop_stats, affected_pixel_count,
    district_flood_stats (list), totals, damaged_roads_total, institution_counts.
    """
    os.makedirs(output_dir, exist_ok=True)

    init_ee(project='earthengine-geemap')

    if district_names is None:
        district_names = [
            'Feni', 'Comilla', 'Chittagong', 'Khagrachhari', 'Noakhali',
            'Moulvibazar', 'Habiganj', 'Brahmanbaria', 'Sylhet', 'Lakshmipur', "Cox's Bazar"
        ]

    # Load district boundaries for the country
    districts = (
        ee.FeatureCollection("FAO/GAUL/2015/level2")
        .filter(ee.Filter.eq('ADM0_NAME', country))
        .filter(ee.Filter.inList('ADM2_NAME', district_names))
    )

    if verbose:
        print("Number of selected districts:", districts.size().getInfo())

    # Sentinel-1 SAR
    sentinel1 = (
        ee.ImageCollection('COPERNICUS/S1_GRD')
        .filterBounds(districts)
        .filter(ee.Filter.eq('instrumentMode', 'IW'))
        .filter(ee.Filter.listContains('transmitterReceiverPolarisation', 'VV'))
        .filter(ee.Filter.eq('orbitProperties_pass', 'DESCENDING'))
        .select('VV')
    )

    pre_flood_sar = sentinel1.filterDate(pre_flood_start, pre_flood_end).median()
    post_flood_sar = sentinel1.filterDate(post_flood_start, post_flood_end).median()

    sar_diff = post_flood_sar.subtract(pre_flood_sar).clip(districts)

    # Flood mask
    sar_flood = sar_diff.lt(-2.0).selfMask()

    # Remove permanent water (JRC)
    jrc = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select('occurrence')
    permanent_water = jrc.gt(90)

    sar_flood_clean = sar_flood.where(permanent_water, 0).selfMask()

    # Map 0: flood mask
    Map0 = geemap.Map(center=[23.5, 91.5], zoom=7)
    Map0.addLayer(sar_flood_clean, {'palette': ['red']}, 'Flood (No Permanent Water)')
    map0_path = save_map(Map0, os.path.join(output_dir, 'map_flood_mask.html'))

    # Affected population
    worldpop = (
        ee.ImageCollection("WorldPop/GP/100m/pop")
        .filterBounds(districts)
        .filterDate("2020-01-01", "2021-12-31")
        .mean()
    )

    flood_binary = sar_flood_clean.gt(0)
    affected_population = worldpop.multiply(flood_binary)

    pop_stats = affected_population.reduceRegion(
        reducer=ee.Reducer.sum(),
        geometry=districts.geometry(),
        scale=100,
        maxPixels=1e13
    ).getInfo() or {}

    Map1 = geemap.Map(center=[23.5, 91.5], zoom=7)
    Map1.addLayer(
        affected_population,
        {'min': 0, 'max': 500, 'palette': ['#90baaf', 'red']},
        'Affected Population'
    )
    Map1.addLayer(districts, {}, "District Boundary")
    map1_path = save_map(Map1, os.path.join(output_dir, 'map_affected_population.html'))

    affected_pixel_count = affected_population.reduceRegion(
        reducer=ee.Reducer.count(),
        geometry=districts.geometry(),
        scale=100,
        maxPixels=1e13
    ).getInfo() or {}

    # Cropland / flooded farmland
    worldcover = ee.ImageCollection("ESA/WorldCover/v200").first().clip(districts)
    cropland_mask = worldcover.eq(40)
    flooded_farmland = flood_binary.multiply(cropland_mask).selfMask()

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
            ).getInfo() or {}
            flooded_area_sqm = stats.get('VV', 0) or 0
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
            ).getInfo() or {}
            pixel_count = pixel_stats.get('VV', 0) or 0
        except Exception as e:
            print(f"Error computing pixel count for {name}: {e}")
            pixel_count = 0

        district_flood_stats.append({
            'name': name,
            'area_sqm': flooded_area_sqm,
            'area_sqkm': flooded_area_sqkm,
            'area_hectares': flooded_area_hectares,
            'pixels': pixel_count
        })

        total_area_sqm += flooded_area_sqm
        total_pixels += pixel_count

    total_area_sqkm = total_area_sqm / 1e6
    total_area_hectares = total_area_sqm / 1e4

    # Add district area and fraction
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

    # Default roads table if not provided
    if roads_km is None:
        roads_km = {
            'Feni': 296, 'Comilla': 723, 'Chittagong': 956, 'Khagrachhari': 389,
            'Noakhali': 372, 'Moulvibazar': 264, 'Habiganj': 324, 'Brahmanbaria': 289,
            'Sylhet': 554, 'Lakshmipur': 306, "Cox's Bazar": 539
        }

    total_damaged_km = 0.0
    for item in district_flood_stats:
        name = item['name']
        fraction = float(item.get('flooded_fraction', 0.0) or 0.0)
        total_roads = roads_km.get(name, 0)
        damaged_km = fraction * total_roads
        item['damaged_roads_km'] = damaged_km
        total_damaged_km += damaged_km

    # Institutions counts
    total_col = total_mad = total_other = 0
    institution_counts = {}
    try:
        import pandas as pd
        df = pd.read_csv(csv_path, dtype=str, encoding='latin1', low_memory=False)
        if 'DISTRICT' in df.columns:
            df['DISTRICT_norm'] = df['DISTRICT'].str.strip().str.lower()
        else:
            df['DISTRICT_norm'] = ''
        if 'INSTITUTE_TYPE' in df.columns:
            df['TYPE_norm'] = df['INSTITUTE_TYPE'].str.strip().str.lower()
        else:
            df['TYPE_norm'] = ''

        is_college = df['TYPE_norm'].str.contains('college', na=False)
        is_madrasha = df['TYPE_norm'].str.contains('madrash|madrasa|madrasha', na=False)
        school_and_college = df['TYPE_norm'].str.contains('school and college', na=False)
        is_school = df['TYPE_norm'].str.contains('school', na=False)
        is_School_or_College = is_college | school_and_college | is_school
        is_other = (~is_school) & (~is_college) & (~is_madrasha) & (df['TYPE_norm'] != '')

        df_col = df[is_School_or_College]
        df_mad = df[is_madrasha]
        df_other = df[is_other]

        districts_norm = [d.lower() for d in district_names]
        counts_col = df_col[df_col['DISTRICT_norm'].isin(districts_norm)].groupby('DISTRICT_norm').size().to_dict()
        counts_mad = df_mad[df_mad['DISTRICT_norm'].isin(districts_norm)].groupby('DISTRICT_norm').size().to_dict()
        counts_other = df_other[df_other['DISTRICT_norm'].isin(districts_norm)].groupby('DISTRICT_norm').size().to_dict()

        for item in district_flood_stats:
            name = item['name']
            n = name.lower()
            c = int(counts_col.get(n, 0))
            m = int(counts_mad.get(n, 0))
            o = int(counts_other.get(n, 0))
            institution_counts[name] = {'colleges': c, 'madrashas': m, 'other_institutes': o}
            total_col += c
            total_mad += m
            total_other += o
    except Exception as e:
        print(f"Error computing institution counts: {e}")

    total_estimated_damaged_institutes = total_col + total_mad + total_other

    # Map 2: flooded farmland
    Map2 = geemap.Map(center=[23.5, 91.5], zoom=7)
    Map2.addLayer(cropland_mask.selfMask(), {'palette': ['yellow']}, 'All Cropland')
    Map2.addLayer(flooded_farmland, {'palette': ['red']}, 'Flooded Farmland')
    Map2.addLayer(districts, {}, "District Boundary")
    map2_path = save_map(Map2, os.path.join(output_dir, 'map_flooded_farmland.html'))

    results = {
        'maps': {
            'flood_mask': map0_path,
            'affected_population': map1_path,
            'flooded_farmland': map2_path
        },
        'pop_stats': pop_stats,
        'affected_pixel_count': affected_pixel_count,
        'district_flood_stats': district_flood_stats,
        'totals': {
            'total_flooded_sqkm': total_area_sqkm,
            'total_flooded_hectares': total_area_hectares,
            'total_flooded_pixels': total_pixels
        },
        'damaged_roads_total_km': total_damaged_km,
        'institution_counts': institution_counts,
        'total_estimated_damaged_institutes': total_estimated_damaged_institutes
    }

    return results


# When run as a script, execute with defaults and save maps locally
if __name__ == '__main__':
    res = run_analysis()
    print("Analysis complete. Maps saved to:")
    for k, v in res['maps'].items():
        print(f" - {k}: {v}")
    print("Totals:", res['totals'])

