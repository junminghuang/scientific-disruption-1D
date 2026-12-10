# 2024-10-13 build-reference-database.py
# convert OpenAlex reference data to HDF5 database for fast calculation of disruptiveness

"""

I want to read a collection of raw data file, extract the reference list information, and save in an HDF5 database file.

Input:
The raw data files are in hundreds of subfolder under "<ROOT>/data-openalex". In each subfolder, there are 
one or more compressed files. Each compressed file contains a plan text file of many lines. Each line is a json object with the following structure:

{'cited_by_api_url': 'https://api.openalex.org/works?filter=cites:W2088963454',
 'cited_by_count': 668,
 'id': 'https://openalex.org/W2088963454',
 'referenced_works': ['https://openalex.org/W1771466104',
                      'https://openalex.org/W1976188025',
                      'https://openalex.org/W1983575849',
                      'https://openalex.org/W1990098960',
                      'https://openalex.org/W2014699779',
                      'https://openalex.org/W2016152645',
                      'https://openalex.org/W2016626208',
                      'https://openalex.org/W2018973618',
                      'https://openalex.org/W2036881812',
                      'https://openalex.org/W2037154775',
                      'https://openalex.org/W2051729589',
                      'https://openalex.org/W2061329346',
                      'https://openalex.org/W2071785575',
                      'https://openalex.org/W2083710838',
                      'https://openalex.org/W2087967008',
                      'https://openalex.org/W2088925773',
                      'https://openalex.org/W2102183493',
                      'https://openalex.org/W2110590541',
                      'https://openalex.org/W2136675301'],
 'referenced_works_count': 19,
 'title': 'Possible Spin Polarization in a One-Dimensional Electron Gas',
 'type': 'article'}

Output:

The output will be an HDF5 database files: "data-intermediate/citing.hdf5".

Procedure:

1. Read the raw data files in the subfolders of "<ROOT>/data-openalex".
2. For each line in the raw data file, extract its 'id', the 'referenced_works' list and the 'cited_by_api_url'.
3. Truncate its 'id' by removing the prefix "https://openalex.org/W", and convert it to int64. This is the ego paper id.
4. Convert the 'referenced_works' list to a list of int64 paper ids by removing the prefix "https://openalex.org/W" of each and converting it to int64.
5. In "data-intermediate/citing.hdf5", in a group named by the last three digits of the ego paper id, save a key-value pair where the key is the ego paper id, and the value is the 'referenced_works' list.

Do this in batch to speed up the process.



Run "ulimit -n" in linux terminal to check the maximum number of open file descriptors.
On Della, this value is 5120.

"""
import csv
import datetime
import os
import json
import gzip
import numpy as np
from pathlib import Path
from utils import prepare_logger, estimate_finish_time, ROOT

FLUSH_INTERVAL = 100000  # Flush grouped data to CSV after every 100,000 lines

def process_file(paper_file, tmp_folder, logger):
    """
    Process a single compressed file and save the reference lists into separate CSV files by group (last three digits of paper ID).
    Flush the data to CSV after every FLUSH_INTERVAL lines to control memory usage.
    
    :param filepath: Path to the compressed file.
    :param output_folder: Folder where CSV files will be saved.
    """
    grouped_data = {}

    # Count the number of processed lines
    line_count = 0
    
    # Read the file and collect data into batches, grouped by the last 3 digits of paper ID
    with gzip.open(paper_file, 'rt', encoding='utf-8') as file:
        for line in file:
            try:
                paper = json.loads(line)
                ego_paper_id = np.int64(paper['id'].replace("https://openalex.org/W", ""))
                referenced_works = np.array([ref.replace("https://openalex.org/W", "") for ref in paper['referenced_works']], dtype=np.int64)
                
                # Determine group name based on the last 3 digits of ego_paper_id
                group_name = str(ego_paper_id)[-3:]
                if group_name not in grouped_data:
                    grouped_data[group_name] = []
                grouped_data[group_name].append((ego_paper_id, referenced_works))

                # Flush data to CSV every FLUSH_INTERVAL lines
                line_count += 1
                if line_count % FLUSH_INTERVAL == 0:
                    save_to_csv(grouped_data, tmp_folder)
                    grouped_data.clear()  # Clear the grouped data after flushing to CSV
                    logger.info(f"Flushed {FLUSH_INTERVAL} lines to CSV. Current file: {paper_file}.")

            except Exception as e:
                logger.error(f"Error processing line: {line[:100]}... Error: {e}")
    
    # Final flush after the loop completes (for any remaining data)
    if grouped_data:
        save_to_csv(grouped_data, tmp_folder)
        grouped_data.clear()
        logger.info(f"Final flush after processing {line_count} total lines. Finished file: {paper_file}.")
# process_file()

def save_to_csv(grouped_data, tmp_folder=ROOT/'data-intermediate/citation-csv'):  # tmp_folder was ROOT/'tmp' in the first version
    """
    Save the grouped data (by the last 3 digits of paper ID) into separate CSV files. In each csv file, each row contains a list of paper IDs,
    where the first paper ID is the ego_paper_id, and the remaining are referenced_works. For example,

    4400684999,1569990960,1752958389,1965032790,1988022841,1995725694, ...

    This row records a paper 4400684999 citing the papers 1569990960, 1752958389, etc.

    :param grouped_data: Dictionary where key is the group name and value is a list of (ego_paper_id, referenced_works).
    :param output_folder: Directory where CSV files will be saved.
    """
    for group_name, paper_references in grouped_data.items():
        output_file = tmp_folder / f"{group_name}-citing.csv"
        
        # Open the CSV file in append mode and write the data
        with open(output_file, 'a', newline='') as csvfile:
            writer = csv.writer(csvfile)
            for ego_paper_id, referenced_works in paper_references:
                writer.writerow(np.append([ego_paper_id], referenced_works))
                
        # print(f"Appended {len(paper_references)} papers to {output_file}")
# save_to_csv()



def process_directory(paper_folder, logger, tmp_folder=ROOT/'data-intermediate/citation-csv'):  # tmp_folder was ROOT/'tmp' in the first version
    """
    Process all compressed files in a directory and subdirectories, with progress estimation.
    
    :param paper_folder: The root directory containing subfolders with compressed files.
    :param output_folder: The folder where grouped CSV files will be saved.
    """
    num_files = sum(1 for _, _, files in os.walk(paper_folder) for file in files if file.endswith('.gz'))
    logger.info(f"Found {num_files} compressed files to process.")
    processed_files = 0

    start_time = datetime.datetime.now()
    for root, _, files in os.walk(paper_folder):
        for file in files:
            if file.endswith('.gz'):
                paper_file = os.path.join(root, file)

                # report progress
                processed_files += 1
                estimate_finish_time(logger, start_time, current_progress=processed_files, target=num_files)
                
                # Check if this file has been processed
                done_flag = tmp_folder / f"{Path(paper_file).parent.name}-{Path(file).stem}.done"
                if done_flag.exists():
                    logger.info(f"File {paper_file} has been processed. Skip.")
                    continue

                # Process the file
                process_file(paper_file=paper_file, tmp_folder=tmp_folder, logger=logger)

                # Flag this file as done
                done_flag.touch(exist_ok=True)
# process_directory()






def convert_csv_to_hdf5(csv_folder, hdf5_filename, logger):
    import h5py   # this release: imported lazily; the HDF5 conversion is not part of the published pipeline
    """ Convert grouped CSV files into a single HDF5 file.
    :param csv_folder: Folder containing the CSV files.
    :param hdf5_filename: The name of the output HDF5 file.
    """
    num_csv_files = sum(1 for _ in Path(csv_folder).glob('*-citing.csv'))  # theoretically, this should be 1000
    logger.info(f'Found {num_csv_files} grouped citing CSV files to convert.')
    with h5py.File(hdf5_filename, 'a') as hdf5_file:
        start_time = datetime.datetime.now()
        for i, csv_file in enumerate(Path(csv_folder).glob('*-citing.csv')):  # csv_file = '<ROOT>/data-intermediate/citation-csv/648-citing.csv'
            logger.info(f'Processing {csv_file.name} ({i+1}/{num_csv_files})')
            # report progress
            # if 0 == i % 10:
            estimate_finish_time(logger, start_time, current_progress=i, target=num_csv_files)
            # Use the filename (without extension) as the group name
            group_name = csv_file.stem.split('-')[0]  # group_name = '648'
            # Create a group for this CSV file
            group = hdf5_file.require_group(group_name)
            # Read the CSV file and write each row as a dataset
            with open(csv_file, 'r') as file:
                reader = csv.reader(file)
                for row in reader:
                    if 0 == len(row):
                        continue
                    ego_paper_id = str(np.int64(row[0]))
                    referenced_works = np.array(row[1:], dtype=np.int64)
                    # Save the referenced works in a dataset named after the ego_paper_id
                    dataset_name = str(ego_paper_id)
                    try:
                        if dataset_name in group:
                            referenced_works = np.unique(np.concatenate((
                                group[dataset_name][()], 
                                referenced_works
                                )))
                            group[dataset_name][...] = referenced_works
                        else:
                            group.create_dataset(name=dataset_name, data=referenced_works, dtype='i8')
                    except Exception as e:
                        logger.error(f"Error processing {row=}, {ego_paper_id=}, ... Error: {e}")
                        raise
    logger.info(f"Conversion completed. Data saved in {hdf5_filename}")
# convert_csv_to_hdf5()

if __name__ == "__main__":
    # Define the directory containing raw data and the folder for grouped CSV output files
    paper_folder = ROOT / 'data-openalex'
    tmp_folder = ROOT / 'data-intermediate/citation-csv'  # tmp_folder was ROOT/'tmp' in the first version
    citing_database = ROOT / 'data-intermediate/citing.hdf5'

    # Create the output directory if it doesn't exist
    os.makedirs(tmp_folder, exist_ok=True)

    # Process the data
    logger = prepare_logger(program_name='build-citing-database', log_file=ROOT / 'experiment/build-citing-database.log')
    # temporarily disable the following line to avoid running the process_directory function, because it's already done but I accidentally delete all .done files. 
    # enable it if we need to re-build the whole database.
    # process_directory(paper_folder, logger=logger, tmp_folder=tmp_folder)
    # logger.info(f"Data successfully saved in grouped CSV files in {tmp_folder}")

    # Convert the grouped CSV files to HDF5
    convert_csv_to_hdf5(csv_folder=tmp_folder, hdf5_filename=citing_database, logger=logger)
