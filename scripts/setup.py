import os
import requests
import urllib3

# Disable SSL warnings for corporate networks
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def download_file(url, filename):
    print(f"⬇️  Downloading {filename}...")
    try:
        response = requests.get(url, verify=False)
        response.raise_for_status()
        with open(filename, "wb") as f:
            f.write(response.content)
        size_kb = os.path.getsize(filename) / 1024
        print(f"✅ Saved {filename} ({size_kb:.1f} KB)")
    except Exception as e:
        print(f"❌ Failed to download {filename}: {e}")

def main():
    # Ensure data dir exists relative to this script
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    data_dir = os.path.join(root_dir, "data")
    
    if not os.path.exists(data_dir):
        os.makedirs(data_dir)

    base_url = "https://github.com/phuse-org/phuse-scripts/raw/master/data/sdtm/cdiscpilot01"
    
    files = {
        "vs.xpt": f"{base_url}/vs.xpt",
        "dm.xpt": f"{base_url}/dm.xpt",
        "lb.xpt": f"{base_url}/lb.xpt",
        "define.xml": f"{base_url}/define.xml"
    }

    print(f"📦 Setting up CDISC Pilot 01 Data in {data_dir}...")
    
    for fname, url in files.items():
        file_path = os.path.join(data_dir, fname)
        if os.path.exists(file_path) and os.path.getsize(file_path) > 1024:
            print(f"   👌 {fname} exists.")
        else:
            download_file(url, file_path)

if __name__ == "__main__":
    main()