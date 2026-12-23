# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

import os
import pandas as pd
import numpy as np
import requests
import zipfile
import tarfile

def download_zenodo_data(url):
    response = requests.get(url)
    if response.status_code == 200:
        r = response.json()
        name = r["metadata"]["title"]

        print("Title:", name)
        print("Creators:", r["metadata"]["creators"])        
        return r  

    else:
        print("Error:", response.status_code, response.text)

def download_zenodo_file(f, path):
    #Retrieves the data from the selected zenodo record
    file_url = f["links"]["self"]
    file_name = f["key"]

    output_path = os.path.join(path, file_name)

    print(f"Downloading: {file_name}")

    with requests.get(file_url, stream=True) as r:
        r.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)

    return output_path

def decompress_file(path):
    dirname, filename = os.path.split(path)
    #TODO: Delete the compressed foler!!

    # ZIP
    if filename.endswith(".zip"):
        print(f"Decompressing ZIP: {filename}")
        with zipfile.ZipFile(path, "r") as z:
            z.extractall(dirname)
        return

    # TAR.GZ or TGZ
    elif filename.endswith(".tar.gz") or filename.endswith(".tgz"):
        print(f"Decompressing TAR.GZ: {filename}")
        with tarfile.open(path, "r:gz") as t:
            t.extractall(dirname)
        return

    # TAR
    elif filename.endswith(".tar"):
        print(f"Decompressing TAR: {filename}")
        with tarfile.open(path, "r:") as t:
            t.extractall(dirname)
        return
    
    else: 
        print(f"No decompression needed: {filename}")

def retrieve_zenodo(record_id,path, dir_name):
    #Url to retrieve
    url = f"https://zenodo.org/api/records/{record_id}"

    #Gets record metadata
    data = download_zenodo_data(url)

    #Creates path for the data
    zen_path = os.path.join(path, 
                            dir_name)
    os.makedirs(zen_path, exist_ok=True) 

    files = [download_zenodo_file(f, zen_path) for f in data["files"]] # type: ignore
    for file in files:
        decompress_file(file)

if __name__ == "__file__":
    # Specifies the zenodo folder and the record folder
    directory_zenodo_data = os.path.join(
        snakemake.output[0]
    )
    directory_zenodo_data.mkdir(parents=True, exist_ok=True)
    record_id = snakemake.params.genmod_record_id

    retrieve_zenodo(record_id,
                    path=directory_zenodo_data, 
                    dir_name='gen_mod_zenodo')