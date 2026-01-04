# app.py
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, flash, jsonify
import os
from research_s1_wp import run_analysis

app = Flask(__name__)
app.secret_key = 'change-this-to-a-secure-key'

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), 'outputs')
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Default districts
DEFAULT_DISTRICTS = [
    'Feni', 'Comilla', 'Chittagong', 'Khagrachhari', 'Noakhali',
    'Moulvibazar', 'Habiganj', 'Brahmanbaria', 'Sylhet', 'Lakshmipur', "Cox's Bazar"
]

@app.route('/')
def index():
    defaults = {
        'country': 'Bangladesh',
        'districts': ', '.join(DEFAULT_DISTRICTS),
        'pre_start': '2024-08-05',
        'pre_end': '2024-08-15',
        'post_start': '2024-08-21',
        'post_end': '2024-09-29'
    }
    return render_template('index.html', defaults=defaults)

@app.route('/run', methods=['POST'])
def run():
    try:
        country = request.form.get('country', 'Bangladesh')
        districts_raw = request.form.get('districts', '')
        districts = [d.strip() for d in districts_raw.split(',') if d.strip()]
        pre_start = request.form.get('pre_start')
        pre_end = request.form.get('pre_end')
        post_start = request.form.get('post_start')
        post_end = request.form.get('post_end')

        if not districts:
            flash("Please enter at least one district.", "error")
            return redirect(url_for('index'))

        print(f"Starting analysis: country={country}, districts={districts}, dates={pre_start} to {pre_end} (pre), {post_start} to {post_end} (post)")
        
        results = run_analysis(
            country=country,
            district_names=districts,
            pre_flood_start=pre_start,
            pre_flood_end=pre_end,
            post_flood_start=post_start,
            post_flood_end=post_end,
            output_dir=OUTPUT_DIR
        )
        
        print("Analysis completed successfully")

        # Convert map file paths to URLs served by /outputs/<filename>
        map_urls = {}
        for k, v in results.get('maps', {}).items():
            filename = os.path.basename(v)
            map_urls[k] = url_for('outputs', filename=filename)
        results['maps'] = map_urls

        return render_template('report.html', results=results)
    
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        flash(f"Error running analysis: {str(e)}", "error")
        return redirect(url_for('index'))

@app.route('/outputs/<path:filename>')
def outputs(filename):
    return send_from_directory(OUTPUT_DIR, filename)

if __name__ == '__main__':
    app.run(debug=True, port=5000)