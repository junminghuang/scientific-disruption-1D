from pathlib import Path
from shutil import copy2 as copyfile
import collections
import datetime
import gc
import getpass  # getpass.getuser() to get linux user name
import glob
import gzip
import inspect
import itertools
import json
import math
import multiprocessing
import numpy
import os  # to join path
import pandas
import pickle
import platform  # to judge debug / release
import re
import scipy.sparse  # sparse matrix
# import sklearn.metrics  # 2022 Dec: this line frequently causes stuck
import string
import subprocess
import sys
import time
import traceback

# some slurm servers come without matplotlib. # if 'SLURM_JOB_ID' not in os.environ:
try:
    import matplotlib
    import matplotlib.pyplot as plt
    # solve compatability issue between pandas and matplotlib
    from pandas.plotting import register_matplotlib_converters
    register_matplotlib_converters()
except ImportError as error:
    print(f'{type(error)} {error}')


# logger
def prepare_logger(program_name='', log_file='', debug=False):
    """ logging handler. Added in 2015."""
    import logging
    import os
    import sys

    # get caller name
    if not program_name:
        import inspect
        try:
            program_name = inspect.stack()[1][1]  # get caller file name
        except:
            pass

    # prepare logger
    logger = logging.getLogger(program_name)
    # logger.setLevel(logging.INFO)
    logger.setLevel(logging.DEBUG)
    formatter = logging.Formatter('[%(asctime)s][%(name)s][%(levelname)s][%(filename)s:%(lineno)s] %(message)s',
                                  '%Y-%b-%d %H:%M:%S')

    # log INFO+ to a file (append mode)
    if log_file:
        logger_info_handler = logging.FileHandler(log_file)  # create a file handler
        logger_info_handler.setLevel(logging.INFO)
        logger_info_handler.setFormatter(formatter)  # create a logging format
        logger.addHandler(logger_info_handler)

        # log DEBUG+ to another file (append mode)
        if debug:
            debug_file = str(log_file).rsplit('.log', 1)[0] + '.debug.log'  # 'xxx.log' -> 'xxx.debug.log'
            logger_debug_file_handler = logging.FileHandler(debug_file)  # create a file handler
            logger_debug_file_handler.setLevel(logging.DEBUG)
            logger_debug_file_handler.setFormatter(formatter)  # create a logging format
            logger.addHandler(logger_debug_file_handler)

    # log DEBUG+ to stdout
    logger_debug_handler = logging.StreamHandler(sys.stdout)
    logger_debug_handler.setLevel(logging.DEBUG)
    logger_debug_handler.setFormatter(formatter)
    logger.addHandler(logger_debug_handler)

    # space 3 lines to indicate a new run
    if log_file:
        with open(log_file, 'a') as writer:
            writer.write(os.linesep + os.linesep + os.linesep)
        if debug:
            with open(debug_file, 'a') as writer:
                writer.write(os.linesep + os.linesep + os.linesep)
    logger.info(f'Program {program_name} starts.')
    return logger
# prepare_logger()

# estimate time
def estimate_finish_time(logger, start_time, current_progress, target, header=''):
  """ estimate the time when the calling process will complete. Added in 2015.

  Usage:
    import datetime
    start_time = datetime.datetime.now()
    pass # do something
    if 0 == current_progress % 100:
      estimate_finish_time(logger, start_time, current_progress = 10, target = 100)

  Parameters:
    logger: logging object
    header: string. A sentence to describe this task. e.g., 'scanning authors'
    start_time: datetime.datetime object
    current_progress: integer. how many items have been processed
    target: integer. how many items in total
    collect_memory: boolean. default False. whether force to release memory
  """
  import datetime

  if 0 == current_progress:
    return
  if header:
    header = header + ':'

  # timer estimates the finish time
  current_time = datetime.datetime.now()
  finish_time = start_time + (current_time - start_time) / current_progress * target
  logger.info('{0} {1:,}/{2:,} done. Expected to finish at {3:%Y-%m-%d %H:%M:%S}.'
               .format(header, current_progress, target, finish_time),
               stacklevel=2)
# estimate_finish_time()

# auto generate color and linestyle for matplotlib
ls_color = itertools.cycle(
    itertools.product(
        *[
            ['-', '--', ':'],  # linestyles
            ['#a6cee3', '#1f78b4', '#b2df8a', '#33a02c', '#fb9a99', '#e31a1c', '#fdbf6f',
             '#ff7f00', '#cab2d6', '#6a3d9a', '#ffff99', '#b15928'],  # colors
        ]))
def get_ls_color():
    """ get a list of combination of linestyle and color
    :usage:
        ls_color = get_ls_color()
        ls, color = next(ls_color)
    """
    return itertools.cycle(
    itertools.product(
        *[
            ['-', '--', ':'],  # linestyles
            ['#a6cee3', '#1f78b4', '#b2df8a', '#33a02c', '#fb9a99', '#e31a1c', '#fdbf6f',
             '#ff7f00', '#cab2d6', '#6a3d9a', '#ffff99', '#b15928'],  # colors
        ]))
# get_ls_color()

def write_to_pickle(data, filename, protocol=4, leave_daily_backup=True):  # protocol=pickle.DEFAULT_PROTOCOL
    """ save data to disk with pickle. prepare a temp filename. try name it with 10 random characters in case overwrite an existent file
    :param data: any object
    :param filename: str or Path object
    :param protocol: int. default: highest.
    :param leave_daily_backup: bool
        if [filename] exists with modification time no later
        than yesterday, keep it as a daily copy instead of replacing it.
        This is useful when we are frequently updating a file at the risk
        of collapse, for example crawling.
    :return: None
    """
    import datetime
    import pickle
    from pathlib import Path
    temp_filename = str(filename) + '.temp'
    Path(temp_filename).parent.mkdir(parents=True, exist_ok=True)  # in case the file's folder has not been created

    # firstly write to a temp file
    pickle.dump(data, open(temp_filename, 'wb'), protocol=protocol)

    # then copy back to overwrite
    filename = Path(filename)
    if filename.exists() and leave_daily_backup:
        modify_date = datetime.datetime.fromtimestamp(filename.stat().st_mtime).date()
        today = datetime.datetime.now().date()
        if modify_date != today:
            filename.rename(str(filename) + modify_date.strftime('.%Y-%m-%d'))
    Path(temp_filename).replace(filename)
# write_to_pickle() ends

def write_to_chunks(data, data_name, folder, num_chunks=100, chunk_format='pickle', logger=None):
    """ 2023-03-04 write large file to small chunks
    :param data: pandas.Series or pandas.DataFrame
    """
    streamed_folder = Path(folder) / f'{data_name}.chunk{chunk_format}'
    streamed_folder.mkdir(parents=True, exist_ok=True)
    # chunk_format = 'txt'
    # chunk_format = 'hdf5'
    chunk_function = {'txt': lambda chunk_data, chunk_file: chunk_data.to_csv(chunk_file, header=None, index=True),
                    'pickle': lambda chunk_data, chunk_file: chunk_data.to_pickle(chunk_file), 
                    'hdf': lambda chunk_data, chunk_file: chunk_data.to_hdf(chunk_file, key='data'),
                    'hdf5': lambda chunk_data, chunk_file: chunk_data.to_hdf(chunk_file, key='data'),
                    }[chunk_format]
    chunk_size = int(len(data) / num_chunks) + 1
    chunk_starts = numpy.arange(start=0, stop=len(data), step=chunk_size)
    ndigits = len(str(max(chunk_starts)))
    for i in chunk_starts:
        chunk_data = data.iloc[i:i+chunk_size]
        chunk_file = streamed_folder / f'chunk-{str(i).rjust(ndigits, "0")}.{chunk_format}'
        chunk_function(chunk_data, chunk_file)
        print(f'{i}/{len(data)} done.')
# write_to_chunks()

""" version compatible with < python 3.3
def write_to_pickle(data, filename, protocol=None):
    import os
    import pickle
    filename = str(filename)
    temp_filename = filename + '.temp'

    # firstly write to a temp file
    with open(temp_filename, 'wb') as file:
        pickle.dump(data, file, protocol=protocol)

    # then copy back to overwrite
    if os.path.isfile(filename):
        os.remove(filename)
    os.rename(temp_filename, filename)

# write_to_pickle() ends
"""

def touch(filename:Path, leave_daily_backup:bool=True):
    """ touch a file (usually a flag file). if it already exists, rename the existent one to avoid overwritting. Added in Apr 2022.
    :param filename: pathlib.Path object or str.
    """
    file = Path(filename)
    if file.exists() and leave_daily_backup:
        modify_date = datetime.datetime.fromtimestamp(file.stat().st_mtime).date()
        today = datetime.datetime.now().date()
        if modify_date != today:
            file.rename(str(file.absolute()) + modify_date.strftime('.%Y-%m-%d'))
    Path(filename).touch(exist_ok=True)  # we don't use file.touch() to avoid potential pointer change of [file]
# touch()

# parallel computing
def multiprocessing_pool(processes, processer,
                         input_feeder, input_len,
                         output_collector,
                         logger=None,
                         batch_size=10000,
                         output_file=None, 
                         processer_initializer=None,
                         output_initialized=None,
                         output_initializer=dict,
                         verbose=False, logger_header='[parallel tasks]'):
    """
    :param processes: int
    :param processer: func, accepts single argument of input data and returns single output
    :param processer_initializer: func or None. To initialize variables that will be used in processer()
    :param input_feeder: func, accepts two int arguments and returns a list of input data
    :param input_len: int
    :param output_initialized: object. to initialize the output variable
	:param output_initializer: func, to initialize the output variable if [output_initialized] is not given
    :param output_file: str or Path object, to save the output. If None (default), I will not save.
    :param output_collector: func, accepts 5 arguments (output, batch_start, batch_end, input_in_this_batch, output_in_this_batch) to save batch results to output variable
    :param logger: logging object
    :param batch_size: int. batch size. how frequently we save check points. 
        a too small batch_size reduces the performance. in a batch, workers process in difference paces. when all tasks in a batch have been assigned, and not all of them are returned, 
        the early finished workers will have to be idle until all tasks are returned and a next batch of tasks are started.
        if no need to save output, simply set it equal to input_len, then workers will not have to wait for each other.
    :return: output
    :sample:

		from common import multiprocessing_pool

		# how to proceed, with an optional initializer
		def processer_initializer():
		    global counter  # this variable will be shared within THIS processer
		    counter = []

        # main processer. proceed one unit. it accepts one argument. if multiple arguments are needed, pack them before sending in, and unpack them in this function.
        # e.g., input_feeder() returns [(1,2,3), (2,3,4), (3,4,5)], and processer(i) starts with    a,b,c=i
		def processer(i):
		    counter.append(i)
		    print(f'input {i} output {i*i}')
		    print(f'this processer has dealed with {counter}')
		    return i*i

		# how to feed processer() with a batch of input data. batch_start and batch_end are int
		input_ = numpy.array(range(10))
		def input_feeder(batch_start, batch_end):
		    return input_[batch_start:batch_end]

		# how to save the proceeded result into an output container
		# batch_start and batch_end are int. output is customized data structure.
		# input_in_this_batch and output_in_this_batch are lists of input / output data instances
		def output_initializer():
		    return dict()
		def output_collector(output, batch_start, batch_end, input_in_this_batch, output_in_this_batch):
		    for i, o in zip(input_in_this_batch, output_in_this_batch):
		        output[i] = o

		output = multiprocessing_pool(
		    processes=2,
		    processer=processer,
		    output_file='test.pickle',
		    input_feeder=input_feeder,
		    input_len=len(input_),
		    output_initializer=output_initializer,
		    output_collector=output_collector,
		    logger=logger,
		    batch_size=5,
		    processer_initializer=processer_initializer)

		*****************************************************************************************************
		input 0 output 0
		input 1 output 1
		this processer has dealed with [0]
		this processer has dealed with [1]
		input 2 output 4
		this processer has dealed with [0, 2]
		input 3 output 9
		input 4 output 16
		this processer has dealed with [1, 3]
		this processer has dealed with [0, 2, 4]
		[2020-Apr-11 13:23:29][DEBUG][common.py:140]  5/10 done. Expected to finish at 2020-04-11 13:23:29.
		input 5 output 25
		input 6 output 36
		this processer has dealed with [1, 3, 5]
		this processer has dealed with [0, 2, 4, 6]
		input 7 output 49
		input 8 output 64
		this processer has dealed with [1, 3, 5, 7]
		this processer has dealed with [0, 2, 4, 6, 8]
		input 9 output 81
		this processer has dealed with [1, 3, 5, 7, 9]
		[2020-Apr-11 13:23:29][DEBUG][common.py:140]  10/10 done. Expected to finish at 2020-04-11 13:23:29.




    :sample:

        def processer(i):
            print(f'input {i} output {i*i}')
            return i*i
        input_ = numpy.array(range(10))
        def input_feeder(start, end):
            return input_[start:end]
        def output_collector(output, input_in_this_batch, output_in_this_batch):
            for i, o in zip(input_in_this_batch, output_in_this_batch):
                output[i] = o

        output = multiprocessing_pool(processes=2, processer=processer, output_file='test.pickle',
                                 input_feeder=input_feeder, input_len=len(input_),
                                 output_initializer=dict, output_collector=output_collector,
                                 logger=logger, batch_size=5, processer_initializer=None)
        print(output)


    :sample:

        def processer_initializer():
            global word_vectorizer
            word_vectorizer = spacy.load('en_core_web_sm')  # change to 'en_core_web_sm' if memory limited

        def vectorize(word):
            return word_vectorizer(word).vector

        # prepare waiting list
        word_list = numpy.array(list(word_idf.keys()))
        word_list = numpy.array([
            word for (word, idf) in word_idf.items()
            if idf < 14.32  # 14.32 = log (len(tweet_table) / 5), we ignore rare words with df < 5
        ])
        logger.info(f'Start calculating vector of {len(word_list):,} words.')
        def input_feeder(batch_start, batch_end):
            return [str(word) for word in word_list[batch_start:batch_end]]  # spacy requires type(word)=str, not numpy.str


        def output_collector(word_vec, batch_start, batch_end, word_in_this_batch, word_vec_in_this_batch):
            for word, vector in zip(word_in_this_batch, word_vec_in_this_batch):
                word_vec[word] = vector

        word_vec = multiprocessing_pool(
            processes=num_workers,
            processer=vectorize,
            output_file=word_vec_file,
            input_feeder=input_feeder,
            input_len=len(word_list),
            output_initializer=dict,
            output_collector=output_collector,
            logger=logger, batch_size=10000,
            processer_initializer=processer_initializer)
    """
    from multiprocessing import Pool
    if logger is None:
        logger = prepare_logger('multiprocessing_pool')
    if 'darwin' == sys.platform:  # running on mac
        logger.error(f'{logger_header} Warning: this function does not work well on mac. Try on linux.')
    logger.info(f'{logger_header} Start multi processing with {processes} workers.')
    if output_file is not None:
        logger.info(f'{logger_header} Will save to [{output_file}].')
    pool = Pool(processes=processes, initializer=processer_initializer)
    if output_initialized is not None:
        output = output_initialized
    else:
        output = output_initializer()

    start_time = datetime.datetime.now()
    for batch_start in numpy.arange(start=0,
                                    stop=input_len,
                                    step=batch_size):
        # split data
        if verbose:
            logger.debug(f'{logger_header} multiprocessing_pool(): start splitting data.')
        batch_end = batch_start + batch_size
        input_in_this_batch = input_feeder(batch_start, batch_end)
        if verbose:
            logger.debug(f'{logger_header} multiprocessing_pool(): input_in_this_batch={input_in_this_batch}')

        # calculate with multiprocessing
        if verbose:
            logger.debug(f'{logger_header} multiprocessing_pool(): start calculating a batch')
        try:
            output_in_this_batch = pool.map(processer, input_in_this_batch)
        except AttributeError as error:
            logger.error(f'multiprocessing_pool(): type(error)={type(error)}, error={str(error)}')
            if str(error).startswith("Can't pickle local object"):
                # https://stackoverflow.com/questions/4690600/python-exception-message-capturing
                logger.error(f'Please define the function processer() at the top level.')
            raise
        if verbose:
            logger.debug(f'{logger_header} multiprocessing_pool(): finish calculating a batch. start output_collector()')
        output_collector(output,
                         batch_start, batch_end,
                         input_in_this_batch, output_in_this_batch)
        # logger.debug(f'sys.getrefcount(input_in_this_batch) = {sys.getrefcount(input_in_this_batch)}')
        # logger.debug(f'sys.getrefcount(output_in_this_batch) = {sys.getrefcount(output_in_this_batch)}')
        assert 2 == sys.getrefcount(input_in_this_batch) == sys.getrefcount(output_in_this_batch)
        del input_in_this_batch  # save memory
        del output_in_this_batch  # save memory
        gc.collect()
        if verbose:
            logger.debug(f'{logger_header} multiprocessing_pool(): finish output_collector()')

        # report progress
        estimate_finish_time(logger, start_time,
                             current_progress=batch_end,
                             target=input_len,
                             header=logger_header)
        if output_file is not None:
            write_to_pickle(data=output, filename=output_file)

    # wrap up
    pool.close()
    if output_file is not None:
        write_to_pickle(data=output, filename=output_file)
    return output
# multiprocessing_pool()

# parallel computing. Added in May 2022.
def multiprocess(func, input_feeder, input_len, processes=2,
                 initializer=None, initargs=(), ordered=True,
                 logger=None, checkpoint=600, logger_header='[daemon]'):
    """ a simplified version of multiprocessing_pool().
    :param func: function. must receive a single argument.
    :param input_feeder: list or generator. will feed [func]
    :param input_len: int. number of inputs
    :param processes: int. number of CPUs
    :param initializer, initargs: function and tuple. to initialize a process. usually load one-time data like dictionary.
    :param logger: logging object.
    :param checkpoint: int. number of seconds to report progress.
    :param logger_header: str
    :return: a list of results, ordered by input order
    :example:

        import multiprocessing
        def func(args):
            a1, a2 = args
            print(f'local argument a1={a1}, local argument a2={a2}, initialized argument={l}')
            return a1+a2

            
        def initializer(b):
            global l
            l = b*b
            print(f'input b={b}. initialized argument={l}')

        multiprocess(func=func, 
                    input_feeder=zip(range(10, 20), range(20, 30)), 
                    input_len=10, 
                    processes=2,
                    initializer=initializer, initargs=(5,),
                    checkpoint=5)

        local argument a1=10, local argument a2=20, initialized argument=25
        local argument a1=11, local argument a2=21, initialized argument=25
        local argument a1=12, local argument a2=22, initialized argument=25
        local argument a1=13, local argument a2=23, initialized argument=25
        local argument a1=14, local argument a2=24, initialized argument=25
        local argument a1=15, local argument a2=25, initialized argument=25
        local argument a1=16, local argument a2=26, initialized argument=25
        local argument a1=17, local argument a2=27, initialized argument=25
        local argument a1=18, local argument a2=28, initialized argument=25
        local argument a1=19, local argument a2=29, initialized argument=25
    """
    if logger is None:
        logger = prepare_logger('multiprocessing()')
    with multiprocessing.Pool(processes=processes, initializer=initializer, initargs=initargs) as pool:
        start_time = datetime.datetime.now()
        if ordered:
            returns = pool.imap(func, input_feeder)
        else:
            returns = pool.imap_unordered(func, input_feeder)
        pool.close() # No more jobs to add. pool will exit when all current jobs are finished.
        logger.info(f'{logger_header} All jobs sent.')
        while returns._index < input_len:
            estimate_finish_time(logger=logger, start_time=start_time, current_progress=returns._index, target=input_len, header=logger_header)
            time.sleep(checkpoint)  # reports progress every 10 minute

        logger.info(f'{logger_header} Block with pool.join().')
        pool.join()  # block here until all jobs are done.
        logger.info(f'{logger_header} pool.join()')
    return list(returns)
# multiprocess()

def detect_sudden_death(sudden_death_signal_file, remove_signal_file=True):
    """ if I find a file with the specified name, stop the calling process by raising an error
    """
    import os
    if os.path.isfile(sudden_death_signal_file):
        if remove_signal_file:
            os.remove(sudden_death_signal_file)
        raise SystemExit('Sudden death as your wish, Sir.')
# detect_sudden_death()

# count number of lines in a text file
def get_lines(filename):
    import subprocess # to run 'wc' shell command
    return int(subprocess.check_output(["wc", "-l", filename]).split()[0])
# get_lines()

# count number of files in a folder
def count_files(folder='.', filename_pattern='*.done'):
    """ example: count_files('/path/to/data', '*.gz') """
    import subprocess # to run shell command
    p1 = subprocess.Popen(['find', folder, '-maxdepth', '1', '-name', filename_pattern], stdout=subprocess.PIPE)
    p2 = subprocess.Popen(["wc", "-l"], stdin=p1.stdout, stdout=subprocess.PIPE)
    p1.stdout.close()  # Allow p1 to receive a SIGPIPE if p2 exits.
    return int(p2.communicate()[0].strip())
# count_files()

# on-demand data structure
import collections.abc
import pickle
class data_on_demand(collections.abc.MutableMapping):
    """ A collection of data items.
        Access like a dictionary. An item is accessed by instance['item']
        Data are stored on disk, and are loaded only when accessed.
        Each item is initialized as None.
        Lastest update: 23 Apr 2020

    :sample:
        class practical_class(data_on_demand):
            def _build_item(self, item):
                if item in self._item_file.keys():
                    self._data[item] = 100
                else:
                    raise ValueError(f'Unknown item {item}')

        k = practical_class(item_file={'a':'a.pickle', 'b':'b.pickle'})
        k['a']  = 5
        print(k['a'])
    """
    from abc import abstractmethod
    import os

    _items = {
        # format: 'pickle' (default, save as a pickle file), 'chunkpickle' (save as a folder with many pickle files), 'chunkhdf' (save as a folder with many hdf files)
        # cpu: how manu CPUs required to calculate this item
        # mem: how many gigabytes of memory required to calculate this item
        # time: how long required to calculate this item
        # dependencies: list of str. other member items required to calculate this item.
        'item_a': dict(cpus=1, mem=4, time='2:00:00', dependencies=[], format='pickle'),
        'item_b': dict(cpus=2, mem=16, time='12:00:00', dependencies=['item_a'], format='chunkpickle'),
    }
    _data_folder = Path('.')

    def __init__(self, item_file=dict(), logger=None):
        self._item_file = item_file
        self._data = {item: None for item in item_file}
        if logger is None:
            self._logger = data_on_demand.prepare_logger('data_on_demand')
        else:
            self._logger = logger

    @staticmethod
    def prepare_logger(program_name='', log_file=''):
        import logging
        import os
        import sys

        # get caller name
        if not program_name:
            import inspect
            try:
                program_name = inspect.stack()[1][1]  # get caller file name
            except:
                pass

        # prepare logger
        logger = logging.getLogger(program_name)
        # logger.setLevel(logging.INFO)
        logger.setLevel(logging.DEBUG)
        formatter = logging.Formatter('[%(asctime)s][%(levelname)s][%(filename)s:%(lineno)s] %(message)s',
                                      '%Y-%b-%d %H:%M:%S')

        # log DEBUG+ to a file (append mode)
        if log_file:
            logger_info_handler = logging.FileHandler(log_file)  # create a file handler
            logger_info_handler.setLevel(logging.DEBUG)
            logger_info_handler.setFormatter(formatter)  # create a logging format
            logger.addHandler(logger_info_handler)

        # log DEBUG+ to stdout
        logger_debug_handler = logging.StreamHandler(sys.stdout)
        logger_debug_handler.setLevel(logging.DEBUG)
        logger_debug_handler.setFormatter(formatter)
        logger.addHandler(logger_debug_handler)

        # space 3 lines to indicate a new run
        # logger.info('');logger.info('');logger.info('')
        logger.info(os.linesep + os.linesep + os.linesep + 'Program {0} starts.'.format(program_name))
        return logger

    # prepare_logger()

    @staticmethod
    def write_to_pickle(data, filename, protocol=4, leave_daily_backup=True):  # protocol=pickle.DEFAULT_PROTOCOL
        """ save data to disk with pickle. prepare a temp filename. try name it with 10 random characters in case overwrite an existent file
        :param data: any object
        :param filename: str or Path object
        :param protocol: int. 0 (default) means the highest.
        :param leave_daily_backup: bool
            if [filename] exists with modification time no later
            than yesterday, keep it as a daily copy instead of replacing it.
            This is useful when we are frequently updating a file at the risk
            of collapse, for example crawling.
        :return: None
        """
        import pickle
        from pathlib import Path
        temp_filename = str(filename) + '.temp'
        Path(temp_filename).parent.mkdir(parents=True, exist_ok=True)  # in case the file's folder has not been created

        # firstly write to a temp file
        pickle.dump(data, open(temp_filename, 'wb'), protocol=protocol)

        # then copy back to overwrite
        filename = Path(filename)
        if filename.exists() and leave_daily_backup:
            modify_date = datetime.datetime.fromtimestamp(filename.stat().st_mtime).date()
            today = datetime.datetime.now().date()
            if modify_date != today:
                filename.rename(str(filename) + modify_date.strftime('.%Y-%m-%d'))
        Path(temp_filename).replace(filename)
    # write_to_pickle() ends

    def __getitem__(self, queried_item):
        # if this is a wrong query
        if queried_item not in self._item_file:
            raise KeyError('data_on_demand(): You are querying an item %s that is not listed as a member item.' % queried_item)
        # if this item has never been used, load it first
        if self._data[queried_item] is None:
            # self._logger.info('Item [%s] has not been loaded. Load it now.' % queried_item)
            self._load_item(item=queried_item)
        # return the item value corresponding to the query
        return self._data[queried_item]
    # __getitem__()

    def __setitem__(self, queried_item, value):
        self._data[queried_item] = value

    def __delitem__(self, queried_item):
        del self._data[queried_item]

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)

    def _load_item(self, item):
        # if this item is finished on disk, load it.
        done_flag_file = Path(self._item_file[item]).with_suffix('.done')
        if done_flag_file.exists():
            # 2023-03-04 load chunk files and group into a single pandas object
            if (item in self._items) and ('format' in self._items[item]) and self._items[item]['format'].startswith('chunk'):
                self._load_item_from_chunk(item)
                return

            # by default, load it from pickle
            self._logger.info('%s has not loaded item [%s]. Load it now from [%s].' % (
            self.__class__.__name__, item, self._item_file[item]))
            try:
                self._data[item] = pickle.load(open(self._item_file[item], 'rb'))
            except AttributeError as error:  # sometimes we meet unexpected errors when using built-in pickle to load pandas pickle files
                self._logger.error('Fail to read [%s] because of error [%s]: [%s]. Try pandas.read_pickle()' % (self._item_file[item], type(error), error))
                self._data[item] = pandas.read_pickle(self._item_file[item])
        # if not, build it.
        else:
            self._build_item(item)
    # _load_item()

    def _offload_item(self, item):
        # offload an item to save memory
        import gc
        self._logger.info('{name} will offload item {item}. '
                          'Changes will be lost if it has not been flushed to disk.'
                          .format(name=self.__class__.__name__, item=item))
        self._data[item] = None
        self._logger.info('{item} has been offloaded. '.format(item=item) +
                          "The memory consumption should be freed immediately. "
                          "If not, please make sure there is no pointer referring to this variable. "
                          "For example, if you have created a shortcut point=data['pub'], the memory of "
                          "data['pub'] won't be freed after I offload it. You need to manually delete "
                          "the shortcut (e.g., del point) to free the memory.")
        gc.collect()

    def _load_item_from_chunk(self, item):
        # 2023-03-04 load chunk files and group into a single pandas object
        assert (item in self._items) and ('format' in self._items[item]) and self._items[item]['format'].startswith('chunk')
        chunk_format = self._items[item]['format'].split('chunk')[1]  # 'txt', 'pickle', 'hdf'
        item_folder = self._data_folder / f"{item}.chunk{chunk_format}"  # Path('<data_folder>/user_following_round0.chunkpickle')
        chunk_function = {'txt': pandas.read_csv,
                        'pickle': pandas.read_pickle, 
                        'hdf': pandas.read_hdf,
                        }[chunk_format]
        self._logger.info(f'{self.__class__.__name__} has not loaded item [{item}]. Load it now from multiple {chunk_format} files in [{item_folder}].')
        self._data[item] = pandas.concat([
            chunk_function(chunk_file)
            for chunk_file in item_folder.glob(f'*.{chunk_format}')
        ], axis=0)
    # _load_item_from_chunk()

    def chunk_yielder(self, item, verbose=True):
        # 2023-03-04 load multiple chunk files and yield every single record
        assert (item in self._items) and ('format' in self._items[item]) and self._items[item]['format'].startswith('chunk')
        chunk_format = self._items[item]['format'].split('chunk')[1]  # 'txt', 'pickle', 'hdf'
        item_folder = self._data_folder / f"{item}.chunk{chunk_format}"  # Path('<data_folder>/user_following_round0.chunkpickle')
        chunk_function = {'txt': pandas.read_csv,
                        'pickle': pandas.read_pickle, 
                        'hdf': pandas.read_hdf,
                        }[chunk_format]
        chunk_files = sorted(item_folder.glob(f'*.{chunk_format}'))
        self._logger.info(f'{self.__class__.__name__} has not loaded item [{item}]. Yield single records from {len(chunk_files):,} {chunk_format} files in [{item_folder}].')
        for chunk_file in chunk_files:
            if verbose:
                self._logger.info(f'Yield single records from [{chunk_file}].')
            chunk_data = chunk_function(chunk_file)
            if isinstance(chunk_data, pandas.DataFrame):
                for idx, row in chunk_data.iterrows():
                    yield idx, row
            elif isinstance(chunk_data, pandas.Series):
                for idx, row in chunk_data.iteritems():
                    yield idx, row
            del chunk_data
    # chunk_yielder()

    @abstractmethod
    def _build_item(self, item):  # should be override
        self._logger.info('%s has never built item [%s]. Build it now' % (self.__class__.__name__, item))
        self._data[item] = 0
        self.flush(item)
        raise NotImplementedError('The method _build_item() should be overriden.')

    def build_all_item(self, errors='raise'):  # build an item if it has never been built (its cache not in disk)
        # errors{‘ignore’, ‘raise’}, default ‘raise’
        import os
        for item, cache_file in self._item_file.items():
            if not os.path.isfile(cache_file):
                try:
                    self._build_item(item)
                except Exception as error:
                    self._logger.error('Error when building [{item}]: {type_error}: {error}.'.format(item=item, type_error=type(error), error=str(error)))
                    self._logger.error(traceback.format_exc())
                    if 'raise' == errors:
                        raise
                    elif 'ignore' == errors:
                        continue

    def flush(self, item):
        if item not in self._item_file:
            raise KeyError('Item %s not registered.' % item)
        else:
            self._logger.info('Save item [%s] to [%s].' % (item, self._item_file[item]))
            data_on_demand.write_to_pickle(data=self._data[item], filename=self._item_file[item])
            done_flag_file = Path(self._item_file[item]).with_suffix('.done')
            done_flag_file.touch(exist_ok=True)
            if isinstance(self._data[item], pandas.Series):
                self._data[item].to_csv(Path(self._item_file[item]).with_suffix('.csv'), header=False)

    def flush_all_item(self):
        for item in self._item_file:
            if self._data[item] is not None:
                self.flush(item)

    def done(self, item):
        """ examine whether an item has been finished. """
        if item not in self._item_file:
            raise ValueError('Request an unknown item {item}.'.format(item=item))
        done_flag_file = Path(self._item_file[item]).with_suffix('.done')
        return done_flag_file.exists()
    # done()

    def yielder(self, item, chunksize=10000, squeeze=True):
        """ Load csv file from disk by chunks to aviod large memory usage. Yield a generator. Added 27 Mar 2022.
        :return: pandas.Series (if squeeze is True) or pandas.Dataframe (if squeeze is False). a slice of data.
        """
        done_flag_file = Path(self._item_file[item]).with_suffix('.done')
        csv_file = Path(self._item_file[item]).with_suffix('.csv')
        if done_flag_file.exists() and csv_file.exists():
            reader = pandas.read_csv(csv_file, index_col=0, header=None, low_memory=True, chunksize=chunksize)  # read index. don't read header.
            for chunk in reader:
                if squeeze:
                    yield chunk.squeeze('columns').rename(item)  # from DataFrame to Series
                else:
                    yield chunk  # return DataFrame
        # if not, throw an error
        else:
            self._logger.error(f'Requested item [{item}] does not have csv file.')
    # yielder()

    # unfinished
    def map(self, keys, mapper='paper_date', cpus=1, key_chunksize=1000, mapper_chunksize=1000000, mapper_totalsize=204545665):
        """ like pandas map() function. 
        Added on 15 Apr 2022.
        :example:
            >>> data = mag_data(logger=logger, raw_mag_folder=RAW_DATA_FOLDER, intermediate_folder=INTERMEDIATE_FOLDER)
            >>> data.map(keys=[548, 761, 1858], mapper='paper_date', mapper_totalsize=204545665)

            548         1990-05-01
            761         2000-01-01
            1858        2013-01-01
            Length: 3

            >>> data.map(keys=pandas.Series(data=[23, 23, 87], index=['a','b','c']), mapper='paper_discipline', mapper_chunksize=100000, mapper_totalsize=165015936)

            a         Life science
            b         Life science
            c         Social sciences
            Length: 3
        """
        import multiprocessing
        if isinstance(keys, list) or isinstance(keys, pandas.Index):
            self._logger.info(f'convert [keys] from {type(keys)} to pandas.Series')
            keys = pandas.Series(index=keys, data=keys)
        self._logger.info(f'map(keys={len(keys):,}\n{keys[:5]}\nmapper={mapper}, cpus={cpus}, key_chunksize={key_chunksize}, mapper_chunksize={mapper_chunksize}, mapper_totalsize={mapper_totalsize})')
        # slice keys into chunks. will process them in parallel.
        # key_chunks = iter(keys.iloc[start:start + key_chunksize] for start in range(0, len(keys), key_chunksize))
        key_chunks = [keys.iloc[start:start + key_chunksize] for start in range(0, len(keys), key_chunksize)]
        self._logger.info(f'slice {len(keys):,} [keys] to {len(key_chunks):,} key_chunks. Each chunk has {key_chunksize:,} keys.')
        pool = multiprocessing.Pool(processes=cpus)
        try:
            # map_processer() will slice mapper into chunks and process in serial.
            # key_mapped = pool.starmap(func=self.map_processer, iterable=iter((key_chunk, mapper, mapper_chunksize, mapper_totalsize) for key_chunk in key_chunks)) # key_mapped is a list of pandas.Series
            key_mapped = pool.starmap(func=self.map_processer, iterable=[(key_chunk, mapper, mapper_chunksize, mapper_totalsize) for key_chunk in key_chunks]) # key_mapped is a list of pandas.Series
        except Exception as error:
            self._logger.error(f'{type(error)} {error} {traceback.format_exc()}')
            self._logger.error(f'Junming 16 Apr 2022: this line may throw [struct.error: \'i\' format requires -2147483648 <= number <= 2147483647] when running in slurm. Recommend to run in shell directly.')
            raise
        return pandas.concat(key_mapped, axis=0)
    # map()

    # unfinished
    def map_processer(self, keys, mapper='paper_date', mapper_chunksize=1000000, mapper_totalsize=204545665):
        """ Added on 15 Apr 2022. """
        worker_id = os.getpid()
        self._logger.info(f'worker {worker_id}. {len(keys):,} keys: \n{keys[:5]}\nmapper={mapper} mapper_chunksize={mapper_chunksize} mapper_totalsize={mapper_totalsize:,}')
        start_time = datetime.datetime.now()
        waiting = len(keys)
        for i, key2value in enumerate(self.yielder(item=mapper, chunksize=mapper_chunksize, squeeze=True)):  # key2value is pandas.Series
            """ key2value =
                548         1990-05-01
                761         2000-01-01
                1858        2013-01-01
                2449        1987-05-01
                3113        2015-02-12
                            ...
                78901505    1969-01-01
                78901984    2012-01-01
                78902256    1990-01-01
                78902780    2010-03-23
                78903163    1977-03-01
                Name: paper_date, Length: 100000, dtype: object
            """
            # keys = keys.replace(key2value)  # this is significantly slower than direct scanning as below
            for key_id, key in keys.iteritems():
                if key in key2value:
                    keys.loc[key_id] = key2value[key]
                    waiting -= 1
                    if waiting == 0:
                        return keys
            estimate_finish_time(logger=self._logger, start_time=start_time, current_progress=i*mapper_chunksize, target=mapper_totalsize, header=f'worker {worker_id} scans {mapper}.csv')
        return keys
    # map_processer()

    def slurm_build(self, item:str, notify:str='user@example.edu',
                    caller:Path=None,
                    work_folder:Path=f'~/experiment/build',
                    environment_name=None,  # 'virus',
                    **kwargs):
        """ prepare and submit a slurm job to build an item
            :param notify: email address
            :param caller: which file I will call to build an item. it should accept argument --build, --cpus, --work_folder
                           default: the file that calls me, e.g., '<project>/code/metrics/metrics.py'
            :param work_folder: path that will put the shell script file and output file
            :return: None
        """
        if caller is None:
            # this line cannot be written in the function definition.
            caller = Path(inspect.stack()[1].filename)

        if not (platform.node().startswith('tiger') or platform.node().startswith('adroit') or platform.node().startswith('della')):
            raise ValueError('slurm_build() should only be called on slurm environment (tiger, adroit, della).')
        self._logger.info(f'slurm_build(item={item}, notify={notify}, caller={caller}, work_folder={work_folder}, environment_name={environment_name})')
        cpus = self._items[item]['cpus']
        mem = max(1, self._items[item]['mem'])  # at least one GB
        time_ = self._items[item]['time']
        # if [time_] is too short, make it more than 1 hour to avoit dropping into tiger-test queen on Princeton tiger server
        total_seconds = max(4000, (datetime.datetime.strptime(time_, "%H:%M:%S") - datetime.datetime.strptime("00:00:00", "%H:%M:%S")).total_seconds())  # make it at least 4000 seconds (slightly more than 1 hour)
        days, seconds = divmod(total_seconds, 60 * 60 * 24)
        time_ = f'{days:.0f}-{datetime.timedelta(seconds=seconds)}'  # slurm acceptable time formats include "minutes", "minutes:seconds", "hours:minutes:seconds", "days-hours", "days-hours:minutes" and "days-hours:minutes:seconds".
        # report
        self._logger.info(f'[{item}] Applying cpus={cpus}, mem={mem}, time={time_}, metrics_fullfile={caller}.')
        if cpus > 40:
            cpus = 40
            self._logger.info(f'[{item}] limit of cpus is adjusted to {cpus}.')

        # prepare shell file
        work_folder = Path(work_folder)
        work_folder.mkdir(exist_ok=True)
        shell_file = work_folder / f'{item}.sh'
        with open(shell_file, 'w') as writer:
            job_name=f"{item}-{cpus}u{mem}m{time_.split(':')[0]}h"
            writer.write(f"""#!/bin/bash
#SBATCH --job-name={job_name}         # create a short name for your job
#SBATCH --nodes=1                # node count
#SBATCH --ntasks=1               # total number of tasks across all nodes. a task is an instance of a running program
#SBATCH --cpus-per-task={cpus}       # cpu-cores per task (>1 if multi-threaded tasks)
#SBATCH --mem-per-cpu={int(mem)}G         # memory per cpu-core (4G per cpu-core is default)
#SBATCH --time={time_}           # total run time limit (HH:MM:SS)
#SBATCH --mail-type=all          # send email on job start, end and fail
#SBATCH --mail-user={notify}
#SBATCH --output=slurm-%j-{job_name}.out  # slurm-[job id]-[item]-?u?m?h.out

ME=${{0##*/}}   # this bash file's name
WORK_FOLDER={work_folder.absolute()}
echo "running [$ME] on [$HOSTNAME] in slurm"
""")
            if environment_name is not None:
                writer.write(f"""echo "module load anaconda3/2022.5"
module load anaconda3/2022.5
echo conda=$(which conda)
echo python3=$(which python3)
echo "source <conda.sh>"
source <conda.sh>  # this line ensures the cluster runs "conda activate" (site-specific; not used by the released pipeline)
echo "conda activate {environment_name}"
conda activate {environment_name}
""")
            writer.write(f"""echo "cd {work_folder}"
cd {work_folder.absolute()}
echo "python3 {caller.absolute()} --build={item} --cpus=${{SLURM_CPUS_PER_TASK}} --work_folder={work_folder}"
python3 {caller.absolute()} --build={item} --cpus=${{SLURM_CPUS_PER_TASK}} --work_folder={work_folder}
""")

        # run shell file
        os.chdir(work_folder)
        shell_command = ['sbatch', str(shell_file)]
        self._logger.info(' '.join(shell_command))
        output = subprocess.check_output(shell_command)  # b'Submitted batch job 650464\n'
        job_id = output.decode().rstrip('\n').split(' ')[-1]  # 650464
        output_file = work_folder / f'slurm-{job_id}-{job_name}.out'  # slurm-[job id]-[item]-?u?m?h.out
        self._logger.info(f'[{item}] task submitted. job id: {job_id}. output file: {output_file}')
        shell_file.rename(work_folder / f"slurm-{job_id}-{job_name}.sh")  # slurm-[job id]-[item]-?u?m?h.sh
        return int(job_id)
    # slurm_build()

# class data_on_demand ends

def kill_process(process_name='crawler.py', except_pid=None):
    """ Kill all processes including a specified script name.
    :param process_name: str.
    :param except_pid: int or None.
        Specify a pid that should not be killed. This is useful to avoid unwanted suiside.
    :return: None
    :sample:
        kill_process(process_name='crawler.py', except_pid=os.getpid())
    """
    import subprocess, signal
    import os
    out, _ = subprocess.Popen(['ps', '-ef'], stdout=subprocess.PIPE).communicate()
    out = out.decode("utf-8").splitlines()
    columns = out[0].lower().split()  # out[0] = 'UID         PID   PPID  C STIME TTY          TIME CMD'
    pid_column = columns.index('pid')
    cmd_column = columns.index('cmd')
    for line in out[1:]:
        line = line.split(maxsplit=len(columns)-1)  # line = ['junming', '111964', '1', '7', '09:39', 'pts/3', '00:05:16', 'python3 crawler.py']. We use maxsplit=len(columns)-1 to avoid splitting 'python3 crawler.py'
        if process_name in line[cmd_column]:  # find process with command 'crawler.py'
            pid = int(line[pid_column])
            if (except_pid is None) or (except_pid != pid):
                print('kill', pid, line[cmd_column])
                os.kill(pid, signal.SIGKILL)
# kill_process()

def system_memory_usage(logger=None):
    import psutil
    if logger is None:
        print(f'System memory usage = {psutil.virtual_memory().used/1000/1000/1000:.1f} GB.')
    else:
        logger.info(f'System memory usage = {psutil.virtual_memory().used/1000/1000/1000:.1f} GB.')

def pandas_memory_usage(table, logger):
    logger.info('index: dtype={dtype}, memory = {memory:,} MB'.format(dtype=table.index.dtype, memory=int(table.index.memory_usage(deep=True) / 1024 / 1024)))
    for column in table.columns:
        logger.info('column [{column}]: dtype={dtype}, memory = {memory:,} MB'.format(column=column, dtype=table[column].dtype, memory=int(table[column].memory_usage(deep=True) / 1024 / 1024)))
# pandas_memory_usage()

def gpu_memory_usage(logger, header=''):
    """
    :return: list of dict. [{'free mem': 5.0, 'total mem': 16.0}, {'free mem': 5.0, 'total mem': 16.0}] values are GPU memory in gigabytes.
    """
    import torch
    if torch.cuda.is_available():
        for i in range(torch.cuda.device_count()):
            logger.info(f'{header} GPU [{i}]: device name = {torch.cuda.get_device_name(i)}. free mem = {torch.cuda.mem_get_info(i)[0] / 1000000000:.1f} GB. total mem = {torch.cuda.mem_get_info(i)[1] / 1000000000:.1f} GB.')
    # return GPU mem in GB
    return [{'free mem': torch.cuda.mem_get_info(i)[0] / 1000000000, 'total mem': torch.cuda.mem_get_info(i)[1] / 1000000000} for i in range(torch.cuda.device_count())]

def weighted_average(a, weights):
    """ calculate weighted average. skip nan.
    if [a] is all-nan, return nan.
    https://github.com/numpy/numpy/blob/v1.19.0/numpy/lib/function_base.py#L280-L419
    :sample:
        weighted_average([1,2,3], [1,2,3])
        weighted_average([1,2,numpy.nan], [1,2,3])
        weighted_average([1,2,3], [1,2,numpy.nan])
        weighted_average(pandas.Series([1,2,numpy.nan]), pandas.Series([1,2,3]))
        weighted_average(pandas.Series([numpy.nan,numpy.nan,numpy.nan]), pandas.Series([1,2,3]))
    """
    import numpy
    a = numpy.asanyarray(a, dtype=float)
    weights = numpy.asanyarray(weights, dtype=float)
    notna = numpy.isfinite(a) & numpy.isfinite(weights)
    if 0 == notna.sum():
        return numpy.nan
    a = a[notna]
    weights = weights[notna]
    weight_sum = weights.sum()
    if numpy.any(weight_sum == 0.0):
        raise ZeroDivisionError("Weights sum to zero, can't be normalized")
    return numpy.multiply(a, weights).sum()/weight_sum
# weighted_average()

def weighted_std(a, weights):
    """ calculate biased weighted standard deviation. skip nan.
    if [a] is all-nan, return nan.
    https://stackoverflow.com/questions/2413522/weighted-standard-deviation-in-numpy
    :sample:
        weighted_std([1,2,3], [1,2,3])
        weighted_std([1,2,numpy.nan], [1,2,3])
        weighted_std([1,2,3], [1,2,numpy.nan])
        weighted_std(pandas.Series([1,2,numpy.nan]), pandas.Series([1,2,3]))
        weighted_std(pandas.Series([numpy.nan,numpy.nan,numpy.nan]), pandas.Series([1,2,3]))
    """
    import numpy
    # check input
    a = numpy.asanyarray(a, dtype=float)
    weights = numpy.asanyarray(weights, dtype=float)
    notna = numpy.isfinite(a) & numpy.isfinite(weights)
    if 0 == notna.sum():
        return numpy.nan
    a = a[notna]
    weights = weights[notna]
    weight_sum = weights.sum()
    if numpy.any(weight_sum == 0.0):
        raise ZeroDivisionError("Weights sum to zero, can't be normalized")
    
    # compute
    mean = weighted_average(a=a, weights=weights)
    variance = numpy.average((a-mean)**2, weights=weights)
    return variance
# weighted_average()

def savefig(fig, filename, hide_top_spine=True, hide_right_spine=True, transparent=True, dpi=300, tight_layout=True, also_semilog=False, also_dark:bool=False):
    """
    :param hide_top_spine: bool. True: hide top spine. False: leave it unchanged.
    :param hide_right_spine: bool. True: hide right spine. False: leave it unchanged.
    :param also_semilog: bool. whether to save a separate copy with yscale in log.
    :param also_dark: bool. Whether to save a a separate copy with dark background.
    """
    filename = Path(filename)
    if tight_layout:
        fig.tight_layout()
    for ax in fig.axes:
        if hide_top_spine:
            ax.spines['top'].set_visible(False)
        if hide_right_spine:
            ax.spines['right'].set_visible(False)
    fig.savefig(filename, transparent=transparent, dpi=dpi)

    # save a separate copy with yscale in log.
    if also_semilog:
        for ax in fig.axes:
            ax.set_yscale('log')
        fig.savefig(filename.parent / f'{filename.stem}-semilog{filename.suffix}', transparent=transparent, dpi=dpi)

    # save a a separate copy with dark background
    if also_dark:
        savefig_dark(fig=fig, filename=filename.parent / f'{filename.stem}-dark{filename.suffix}', hide_top_spine=hide_top_spine, hide_right_spine=hide_right_spine, transparent=transparent, dpi=dpi, tight_layout=tight_layout)
# savefig()

def savefig_dark(fig, filename, hide_top_spine=True, hide_right_spine=True, transparent=True, dpi=300, tight_layout=True):
    """ save a dark version of a figure 
    :param transparent: bool. True to set transparent background. False to set black background.
    """

    if tight_layout:
        fig.tight_layout()
    for ax in fig.axes:
        ax.spines['top'].set_visible(not hide_top_spine)
        ax.spines['right'].set_visible(not hide_right_spine)

    # Set the dark background
    if not transparent:
        fig.patch.set_facecolor('black')
    for ax in fig.axes:
        if not transparent:
            ax.set_facecolor('black')

    # Set the text properties to white
        ax.set_xlabel(ax.get_xlabel(), color='white')  # Preserve the xlabel
        ax.set_ylabel(ax.get_ylabel(), color='white')  # Preserve the ylabel
        ax.set_title(ax.get_title(), color='white')  # Preserve the title
        ax.tick_params(axis='both', which='both', colors='white', grid_color='white', grid_alpha=0.5)  # Set ticks to white

    # Re-create the legend in the dark plot with a white label
        if ax.get_legend() is not None:
            if not transparent:
                ax.get_legend().get_frame().set_facecolor('black')  # Change the background color
            ax.get_legend().get_frame().set_edgecolor('white')  # Change the border color of the legend
            for label in ax.get_legend().get_texts():  # change the text color to white
                label.set_color('white')

    # Adjust spines color (set spines to white, while respecting the visibility status of original spines)
        for spine in ax.spines.values():
            if spine.get_visible():  # Check if the spine is visible
                spine.set_color('white')  # Set visible spines to white
    
    # Change the color of all text elements to white
        for text in fig.texts + ax.texts:
            text.set_color('white')
        
    # Save the figure with a dark background
    if transparent:
        fig.savefig(filename, transparent=transparent, dpi=dpi)
    else:
        fig.savefig(filename, transparent=transparent, dpi=dpi, facecolor='black', edgecolor='white')
# savefig_dark()

def dict_hash(dictionary, size=2**13) -> str:
    """ return a unique identifier by calculating a numeric hash given a dictionary.
    :param size: int. approximate volume of non-conflicting keys. usually takes a large number like 1e3 or 1e4, but not necessarily be too large (consuming much memory)
    :example:
        dict_hash({'a':1, 'b':2})
    """
    dictionary = {k:v for (k,v) in dictionary.items() if not pandas.isna(v)}
    for key in dictionary:
        if isinstance(dictionary[key], numpy.int64) or isinstance(dictionary[key], numpy.int32):
            dictionary[key] = int(dictionary[key])  # numpy.int64 is not supported by json so we have to convert them to python.int before serializing to json
    return str( hash(json.dumps(dictionary, sort_keys=True)) % size )
# dict_hash()

def pandas_fast_select(table_or_series, isin_set, assume_unique=True):
    """ fast return a subset of a pandas.DataFrame, by selecting table.index which are in isin_set.
    It is fine if isin_set contains elements not in table.index.
    This is much faster than table.loc[isin_set, :] or table.reindex(isin_set)
    :param table: pandas.DataFrame that we need to select from
    :param isin_set: numpy.array.
    :param assume_unique: bool. Whether both table.index and isin_set are unique sets.
    :return: pandas.DataFrame
    :sample:
        table = pandas.DataFrame([[1,2,3], [10,20,30], [100,200,300]], index=[1, 10, 100])
        pandas_fast_select(table, isin_set=[1,100,1000])
               0    1    2
        1      1    2    3
        100  100  200  300

    2022-08-10 known bug: if table_or_series.index and isin_set are not the same type, the result could be weird.
    """
    import numpy
    import pandas
    selector = numpy.isin(element=table_or_series.index, test_elements=isin_set, assume_unique=assume_unique)  # array of boolean
    if isinstance(table_or_series, pandas.DataFrame):
        return table_or_series.loc[selector, :]
    elif isinstance(table_or_series, pandas.Series):
        return table_or_series.loc[selector]
    else:
        raise ValueError(f'Unsupported type(table_or_series) = {type(table_or_series)}')
# pandas_fast_select()

def archive_script(script_file, logger, archive_folder):
    for current_file in [Path(script_file), Path(__file__)]:  # Path(__file__).name = 'common.py
        current_file = current_file.absolute()
        archive_file = (archive_folder / current_file.name.replace('.py', datetime.datetime.now().strftime('-%Y-%m-%d-%H-%M-%S.py'))).absolute()
        logger.info(f'copy script_file [{current_file}] to archive_file [{archive_file}]')
        copyfile(current_file, archive_file)
        logger.info(f'save a backup of {current_file.name} at {archive_file}')
# archive_script()

def find_files(folder=Path('.'), filename_pattern='*.done', extract_function=lambda file: file.stem):
    """ find a list of files with given file name pattern in a given folder. extract information from file names if needed.
    :sample: 
        find_files(folder=Path('../data-profile'), filename_pattern='*-profile.done', extract_function=lambda file: numpy.int64(file.stem.split('-')[0])
        Say there are files [1-profile.done, 2-profile.done, 3-profile.done]
        It returens a list [1, 2, 3]
    """
    return [extract_function(file) for file in Path(folder).glob(filename_pattern)]
# find_files()

def skip_existing(idx_list, target_folder, filename_pattern='{}-profile.done', extract_function=lambda file: numpy.uint64(file.stem.split('-')[0]), logger=None):
    """ skip existing files when crawling a list of id. First introduced in the virus project in Sep 2021.
    :param filename_pattern: could be '{}-profile.done' or '*-profile.done', where * or {} represents the ID
    :sample:
        userid_list = skip_existing(
            idx_list=[783214,2244994945,6253282,99823263], 
            target_folder=Path('../data-profile'), 
            filename_pattern='{}-profile.done', 
            extract_function=lambda file: USERID_TYPE(file.stem.split('-')[0]),  # extract 6080 from './data-profile/6080-profile.done'
            logger=None)
        userid_list = skip_existing(
            idx_list=[783214,2244994945,6253282,999], 
            target_folder=Path('../data-twitter-network-v1-2021oct'), 
            filename_pattern='{}-following.done', 
            extract_function=lambda file: USERID_TYPE(file.stem.split('-')[0]),  # extract 999 from './data-twitter-profile-v2/999-following.done'
            logger=None)
    """
    target_folder = Path(target_folder)
    if logger is None:
        logger = prepare_logger('skip_existing()')
    # deprecated: the following 7 lines are too slow.
    # # if there are a small number of idx, check one by one whether they have been crawled
    # if len(idx_list) < 100:
    #     search_pattern = filename_pattern.replace('*', '{}')  # '*-profile.done'
    #     idx_list = [idx for idx in idx_list
    #         if not (target_folder / search_pattern.format(idx)).exists()
    #     ]
    #     logger.info(f"Skip units crawled in [{target_folder}]. Will crawl {len(idx_list):,} units.")
    # if there are a larger number of idx, compare them with the crawled idx list
    search_pattern = filename_pattern.replace('{}','*')  # '*-profile.done'
    logger.info(f'Searching [{target_folder/search_pattern}] ...')
    existing_idx_list = [extract_function(file) for file in target_folder.glob(search_pattern)]  # Path(target_folder).glob(search_pattern) gives './data-twitter-profile-v2/6080-profile.done', then extract_function() returns idx=6080
    logger.info(f'Find {len(existing_idx_list):,} existing IDs: {existing_idx_list[:10]}')
    # idx_list = list(set(idx_list) - set(existing_idx_list))  # this line loses the order. we use the below 4 lines instead.
    existing_idx_list = set(existing_idx_list)
    idx_list = [idx for idx in idx_list if idx not in existing_idx_list]
    from collections import OrderedDict
    idx_list = list(OrderedDict.fromkeys(idx_list))  # remove duplicate
    logger.info(f"Skip {len(existing_idx_list):,} units crawled as [{target_folder/search_pattern}]. Will crawl {len(idx_list):,} units.")
    return idx_list
# skip_existing()

# detect whether a pandas dataframe / series is sparse
def pandas_is_sparse(table_or_series):
    if isinstance(table_or_series, pandas.Series):
        return pandas.api.types.is_sparse(table_or_series)
    elif isinstance(table_or_series, pandas.DataFrame):
        return all(pandas.api.types.is_sparse(table_or_series[column]) for column in table_or_series.columns)
# pandas_is_sparse

# calculate neighbor average score
def calculate_neighbor_average(Sud, Auu, Cu=None, Cud=None, verbose=False):
    """ First introduced in virus project in Nov 2021.
    Sud: sentimnt-user-day. <class 'pandas.DataFrame'>
        Score matrix. row: user. col: date. value: user score on a date (float)
        missing data is nan.
    Cu: characteristic-user. pandas.Series
        user characteristic series. row: user. value: user characteristic (float)
        missing data is not allowed. everyone must have a value (can be zero).
    Cud: characteristic-user-day. <class 'pandas.core.frame.DataFrame'>
        user date characteristic matrix. row: user. col: date. value: user characteristic on a scoring day (float), otherwise 0
        missing data is 0.
    Auu: adjacency-user-user. <class 'scipy.sparse.csr.csr_matrix'>
        adjacency 0-1 matrix. row: following user. col: followed user. 
        missing data is 0.
        
        
    Iud: indicator-user-day. <class 'pandas.core.frame.DataFrame'>
        user date score indicator 0-1 matrix. row: user. col: date. value: whether user score on a date (0 or 1)
        indicator of Sud.
        missing data is 0.
    N: Numerator. <class 'scipy.sparse.csr.csr_matrix'>
        dividend matrix. row: user. col: date. value: sum of Cu/Cud of this user's scored neighrbors on this date
        missing data is 0.
    D: denominator. <class 'numpy.ndarray'>
        divisor matrix. row: user. col: date. value: num of Cu/Cud of this user's scored neighrbors on this date
        missing data is 0.
    Cad: characteristic-neighbor-average-day. <class 'pandas.core.frame.DataFrame'>
        neighbor average matrix. row: user. col: date. value: num of Cu/Cud of this user's scored neighrbors on this date
        missing data is nan.
        
        
    :sample:
        n_users = 5
        n_dates = 7
        Cu = pandas.Series(dict(a=0,b=10,c=20,d=30,e=40))
        user_date_score = scipy.sparse.random(m=n_users, n=n_dates, density=0.5, format='csr', random_state=798, data_rvs=numpy.random.randn)
        user_date_score[user_date_score == 0] = numpy.nan
        user_date_score[user_date_score != 0] = numpy.ceil(user_date_score[user_date_score != 0] * 3)
        Sud = pandas.DataFrame(data=user_date_score.A, index=['a','b','c','d','e'], columns=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'])
        Auu = scipy.sparse.random(m=n_users, n=n_users, density=0.5, format='csr', random_state=798).astype(bool).astype(int).A
        numpy.fill_diagonal(Auu, 0) # no self-link
        Auu = scipy.sparse.csr_matrix(Auu)

        # neighbor average characteristic
        Cad = calculate_neighbor_average(Sud=Sud, Auu=Auu, Cu=Cu, Cud=None, verbose=True)
        #        M    Tu          W    Th     F    Sa    Su
        # a   NaN   NaN        NaN   NaN   NaN   NaN   NaN
        # b  20.0  20.0  20.000000  20.0   NaN  20.0   NaN
        # c  15.0  25.0  16.666667  20.0  25.0  30.0  40.0
        # d   0.0  40.0  20.000000  20.0  40.0   NaN  40.0
        # e   NaN  10.0  10.000000   NaN  10.0   NaN   NaN
        
        # neighbor average score
        Sad = calculate_neighbor_average(Sud=Sud, Auu=Auu, Cu=None, Cud=Sud, verbose=True)
        #       M   Tu    W   Th    F   Sa   Su
        # a  NaN  NaN  NaN  NaN  NaN  NaN  NaN
        # b  3.0  0.0  0.0 -3.0  NaN  0.0  NaN
        # c  4.0  1.0  0.0  2.0  1.0  1.0  3.0
        # d  4.0 -3.0  1.5  2.0  2.0  NaN  3.0
        # e  NaN  5.0 -3.0  NaN  0.0  NaN  NaN
        # Note that Sad could be different because user_date_score takes fixed positions but random values
    """
    import numpy
    import pandas
    import scipy.sparse

    # check input
    print(f'Sud.shape={Sud.shape}, Cu.shape={Cu.shape if Cu is not None else None}, Cud.shape={Cud.shape if Cud is not None else None}')
    if (Cu is not None) and (1 == len(Cu.shape)) and (Cud is None):
        assert all(Cu.index == Sud.index) # make sure Cu and Sud using the same user list
        assert 0 == Cu.isna().sum()  # make sure Cu is fully filled
        assert Auu.shape[0] == Auu.shape[1] == Cu.shape[0] == Sud.shape[0]  # make sure Cu, Sud, Adj using the same user size
        if verbose:
            print('Cu (user characteristic)\n', Cu)
    elif (Cu is None) and (Cud is not None) and (2 == len(Cud.shape)):
        assert all(Cud.columns == Sud.columns) # make sure Sud and Cud using the same date list
        assert Auu.shape[0] == Auu.shape[1] == Cud.shape[0] == Sud.shape[0]  # make sure Cud, Sud, Adj using the same user size
        if verbose:
            print('Cud (user date characteristic)\n', Cud)
    elif (Cu is not None) and (1 == len(Cu.shape)) and (Cud is not None) and (2 == len(Cud.shape)):
        print('Both Cu and Cud are correctly specified. Cud will be ignored.')
        assert 0 == Cu.isna().sum()  # make sure Cu is fully filled
        assert Auu.shape[0] == Auu.shape[1] == Cu.shape[0] == Sud.shape[0]  # make sure Cu, Sud, Adj using the same user size
    elif (Cu is None) and (Cud is None):
        print('Neither Cu or Cud is specified. Please specify either.')
        raise ValueError
    else:
        print(f'Cu=\n{Cu}\nCud=\n{Cud}')
        print('Neither Cu or Cud is correctly specified. Please specify either.')
        raise ValueError
    if verbose:
        print('Sud (user date score)\n', Sud)
        print('Auu (adjacency)\n', Auu.A)

    # calulate matrix Iud: 0-1 matrix indicating who have scores on each day
    Iud = scipy.sparse.csr_matrix(Sud.notna().astype(int)) # Sud.notna().astype(int)
    if verbose:
        print('Iud\n', Iud)
        
    # if Cu is specified instead of Cud, construct Cud as a diag matrix of Cu, multiplied with Iud
    if Cu is not None:  # c is a list / series
        # Cud = numpy.diag(Cu).dot(Iud)
        Cud = scipy.sparse.diags(Cu.values, format='csr').dot(Iud)  # Cud is numpy.array. this line is equivalent to the above line but consumes significantly less memory
    Cud = scipy.sparse.csr_matrix(Cud)
    Cud.data = numpy.nan_to_num(Cud.data, copy=False, nan=0)   # convert all missing data NaN to zero. otherwise the next step Auu.dot(Cud) will be incorrect.
    # Cud = scipy.sparse.csr_matrix(numpy.nan_to_num(Cud, nan=0))  # convert all missing data NaN to zero. otherwise the next step Auu.dot(Cud) will be incorrect.
    if verbose:
        print('Cud (user date characteristic)\n', Cud.A)
        
    # for each user on each date, calculate sum and num of his neighbor characteristics
    N = Auu.dot(Cud)
    D = Auu.dot(Iud)
    if verbose:
        print('N=Auu * Cud\n', N.A)
        print('D\n', D)

    # for each user on each date, calculate average of his neighbor characteristics
    Cad = pandas.DataFrame(data=numpy.where(D.A==0, numpy.nan, N/D), index=Sud.index, columns=Sud.columns)
    if verbose:
        print('Cad=N ./ D\n', Cad)
        for var in ['Sud', 'Cu', 'Iud', 'Cud', 'N', 'D', 'Cad']:
            print(f'{var}: {type(locals()[var])}')
            
    # wrap up
    return Cad
# calculate_neighbor_average()

def build_adjacency_matrix_from_dict_of_list(adjacency_dict_of_list, id_list=None, adjacency_matrix_file='adjacency_matrix.npz', id2row_file='id2row.pickle', row2id_file='row2id.pickle'):
    """
    :param adjacency_dict_of_list: dict or pandas.Series of list
    :param id_list: list, numpy.array, or None. IDs allowed in the matrix.
    :example:
        import pandas
        adjacency_dict_of_list = pandas.Series({'1Mon':['2Tue', '3Wed', '4Thu', '5Fri'], '2Tue': ['3Wed', '5Fri'], '3Wed': ['1Mon', '2Tue', '5Fri'], '4Thu': ['1Mon', '2Tue', '5Fri'], '5Fri': ['1Mon', '2Tue']})
        print(adjacency_dict_of_list)
        adjacency_matrix, id2row, row2id = build_adjacency_matrix_from_dict_of_list(adjacency_dict_of_list, id_list=None)
        print(id2row)
        print(adjacency_matrix.A)
        adjacency_matrix, id2row, row2id = build_adjacency_matrix_from_dict_of_list(adjacency_dict_of_list, id_list=['1Mon', '2Tue', '3Wed'])
        print(id2row)
        print(adjacency_matrix.A)
        
        1Mon    [2Tue, 3Wed, 4Thu, 5Fri]
        2Tue                [3Wed, 5Fri]
        3Wed          [1Mon, 2Tue, 5Fri]
        4Thu          [1Mon, 2Tue, 5Fri]
        5Fri                [1Mon, 2Tue]
        dtype: object
        {'1Mon': 0, '2Tue': 1, '3Wed': 2, '4Thu': 3, '5Fri': 4}
        [[0 1 1 1 1]
         [0 0 1 0 1]
         [1 1 0 0 1]
         [1 1 0 0 1]
         [1 1 0 0 0]]
        {'1Mon': 0, '2Tue': 1, '3Wed': 2}
        [[0 1 1]
         [0 0 1]
         [1 1 0]]
    """
    from pathlib import Path
    import numpy
    import pandas
    import scipy.sparse
    
    if Path(adjacency_matrix_file).exists() and Path(id2row_file).exists() and Path(row2id_file).exists():
        adjacency_matrix = scipy.sparse.load_npz(adjacency_matrix_file)  # 100 x 100
        id2row = pandas.read_pickle(id2row_file)  # 0-1,000,000 mapped to 0-100
        row2id = pandas.read_pickle(row2id_file)  # 0-100 mapped to 0-1,000,000
        return adjacency_matrix, id2row, row2id

    # load following links between id
    # merge a list of id. this will be the base of id2row and row2id. make sure the i-th user in user_daily_favorability is the i-th row in user_following_matrix
    if id_list is not None:
        id_list = sorted(set(id_list).intersection(adjacency_dict_of_list.keys()))  # id_list = [17, 187, 224, 291, 380, 409, 418, 422, 509, 528, 544, ...]
    else:
        id_list = sorted(adjacency_dict_of_list.keys())
    id2row = {id: row for (row, id) in enumerate(id_list)}  # id2row[17] = 0 : user 17 is located in the 0th row in user_daily_favorability and following_matrix
    row2id = {row: id for (row, id) in enumerate(id_list)}  # list(row2id.values())[:5] = [17, 187, 224, 291, 380]
    write_to_pickle(data=id2row, filename=id2row_file, protocol=4, leave_daily_backup=True)
    write_to_pickle(data=row2id, filename=row2id_file, protocol=4, leave_daily_backup=True)

    # build a following matrix from ego (row) to following / friend (column). using continuous row_id instead of id. user_following_matrix.shape = (174329, 174329)
    adjacency_tuples = [
            (id2row[id_start], id2row[id_end])  # a tuple of row_id (ego) and row_id (following)
            for id_start in id_list
            for id_end in adjacency_dict_of_list[id_start]  # adjacency_dict_of_list[id] is a list of id that this user follows
            if id_end in id2row
        ] # list of 43,945,137 tuples. [(ego_row_id, following_row_id), (ego_row_id, following_row_id), (ego_row_id, following_row_id), ...]
    id_start_list, id_end_list = zip(*adjacency_tuples)  # two aligned lists. ego_rowid_list is a list of 43,945,137 row_id (ego id) allowing duplicates. neighbor_rowid_list is a list of 43,945,137 row_id (ego's neighbor id) allowing duplicates
    adjacency_matrix = scipy.sparse.csr_matrix( ([1]*len(id_start_list), (id_start_list, id_end_list)), shape=(len(id2row), len(id2row)), dtype=int )
    scipy.sparse.save_npz(file=adjacency_matrix_file, matrix=adjacency_matrix)
    return adjacency_matrix, id2row, row2id
# build_adjacency_matrix_from_dict_of_list()

from collections.abc import MutableMapping
class multiprocessing_shared_dict(MutableMapping):
    """ shared dictionary between multi processes
    :usage:
        from common import multiprocessing_shared_dict
        tasks = multiprocessing_shared_dict(cache_file='test.pickle', dictionary={0:0, 1:0, 2:0, 3:0, 4:0, 5:0}, verbose=False, pickle_protocol=4)
        tasks[10] = 100
        print(tasks)
        print(len(tasks))
        print(10 in tasks)
        pop_key, pop_value = tasks.pop(random=False)
        print(pop_key, pop_value)
        pop_key, pop_value = tasks.pop(random=True)
        print(pop_key, pop_value)

    :sample:
        # multiprocessing_shared_dict.py

        class multiprocessing_shared_dict(MutableMapping):
            ...

        import os
        import traceback
        def consumer(tasks, process_id=os.getpid()):
            # this function must be written in a file and be imported, instead of being defined with main function. this is a known bug of multiprocessing
            import datetime
            import time
            import random
            tasks.log(f'consumer starts. {tasks}', pid=process_id)
            life = 10
            while 0 < life:
                life -= 1
                time.sleep(0.1)
                try:
                    # pop
                    tasks.log(f'queries {tasks}', pid=process_id)
                    pop_key, pop_value = tasks.pop(pid=process_id, random=True)
                    tasks.log(f'pops ({pop_key}, {pop_value})', pid=process_id)
                    tasks.log(f'queries {tasks}', pid=process_id)

                    # add
                    new_key = random.randint(0, 5)
                    new_value = process_id
                    tasks.log(f'queries {tasks}', pid=process_id)
                    if new_key in tasks:
                        pass
                        tasks.log(f'skips adding ({new_key}, {new_value})', pid=process_id)
                    else:
                        tasks.log(f'adds ({new_key}, {new_value})', pid=process_id)
                        tasks[new_key] = new_value
                except Exception as error:
                    tasks.log(f'{type(error)} {error} {traceback.format_exc()}', pid=process_id)
                    break
            tasks.log(f'consumer finishes', pid=process_id)
        # consumer()

        # demo
        if __name__=="__main__":
            import multiprocessing
            from multiprocessing_shared_dict import multiprocessing_shared_dict, consumer
            tasks = multiprocessing_shared_dict(cache_file='test.pickle', dictionary={0:0, 1:0, 2:0, 3:0, 4:0, 5:0}, verbose=True, pickle_protocol=3)
            for i in range(6, 10):
                tasks[i] = 0
            tasks.log(f'client_waiting_tasks: {tasks}', pid='daemon')
            for i in range(5):
                multiprocessing.Process(target=consumer, args=(tasks,)).start()
            tasks.log('finish', pid='daemon')

        (base) python3 multiprocessing_shared_dict.py
        2022-01-09 17:30:51.585899 pid='' multiprocessing_shared_dict v11
        2022-01-09 17:30:57.372343 pid='daemon' tasks: {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 8: 0, 9: 0}
        2022-01-09 17:30:57.402797 pid='daemon' finish
        2022-01-09 17:30:58.572110 pid='' pull() starts
        2022-01-09 17:30:58.574220 pid='' pull() finishes
        2022-01-09 17:30:58.574436 pid=86206 consumer starts. {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 8: 0, 9: 0}
        2022-01-09 17:30:58.590356 pid='' pull() starts
        2022-01-09 17:30:58.590413 pid='' pull() starts
        2022-01-09 17:30:58.590474 pid='' pull() starts
        2022-01-09 17:30:58.592283 pid='' pull() finishes
        2022-01-09 17:30:58.592311 pid='' pull() finishes
        2022-01-09 17:30:58.592406 pid='' pull() finishes
        2022-01-09 17:30:58.592467 pid=86209 consumer starts. {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 8: 0, 9: 0}
        2022-01-09 17:30:58.592499 pid=86210 consumer starts. {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 8: 0, 9: 0}
        2022-01-09 17:30:58.592606 pid=86208 consumer starts. {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 8: 0, 9: 0}
        2022-01-09 17:30:58.593230 pid='' pull() starts
        2022-01-09 17:30:58.595038 pid='' pull() finishes
        2022-01-09 17:30:58.595209 pid=86207 consumer starts. {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 8: 0, 9: 0}
        2022-01-09 17:30:58.674844 pid='' pull() starts
        2022-01-09 17:30:58.675800 pid='' pull() finishes
        2022-01-09 17:30:58.676125 pid=86206 queries {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 8: 0, 9: 0}
        2022-01-09 17:30:58.677620 pid=86206 pops (8, 0)
        2022-01-09 17:30:58.677847 pid='' pull() starts
        2022-01-09 17:30:58.678348 pid='' pull() finishes
        2022-01-09 17:30:58.678521 pid=86206 queries {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 9: 0}
        2022-01-09 17:30:58.678851 pid='' pull() starts
        2022-01-09 17:30:58.679305 pid='' pull() finishes
        2022-01-09 17:30:58.679479 pid=86206 queries {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 9: 0}
        2022-01-09 17:30:58.679687 pid='' pull() starts
        2022-01-09 17:30:58.680120 pid='' pull() finishes
        2022-01-09 17:30:58.680268 pid=86206 skips adding (0, 86206)
        2022-01-09 17:30:58.695161 pid='' pull() starts
        2022-01-09 17:30:58.695161 pid='' pull() starts
        2022-01-09 17:30:58.695161 pid='' pull() starts
        2022-01-09 17:30:58.695825 pid='' pull() starts
        2022-01-09 17:30:58.696317 pid='' pull() finishes
        2022-01-09 17:30:58.696375 pid='' pull() finishes
        2022-01-09 17:30:58.696425 pid='' pull() finishes
        2022-01-09 17:30:58.696723 pid=86210 queries {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 9: 0}
        2022-01-09 17:30:58.696741 pid=86208 queries {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 9: 0}
        2022-01-09 17:30:58.696993 pid=86209 queries {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 9: 0}
        2022-01-09 17:30:58.697187 pid='' pull() finishes
        2022-01-09 17:30:58.697368 pid=86208 pop() waits
        2022-01-09 17:30:58.697592 pid=86207 queries {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0, 9: 0}
        2022-01-09 17:30:58.697678 pid=86209 pop() waits
        2022-01-09 17:30:58.698126 pid=86207 pop() waits
        2022-01-09 17:30:58.698353 pid=86210 pops (9, 0)
        2022-01-09 17:30:58.698582 pid='' pull() starts
        2022-01-09 17:30:58.699190 pid='' pull() finishes
        2022-01-09 17:30:58.699428 pid=86210 queries {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0}
        2022-01-09 17:30:58.699768 pid='' pull() starts
        2022-01-09 17:30:58.700334 pid='' pull() finishes
        2022-01-09 17:30:58.700590 pid=86210 queries {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0}
        2022-01-09 17:30:58.700820 pid='' pull() starts
        2022-01-09 17:30:58.701408 pid='' pull() finishes
        2022-01-09 17:30:58.701569 pid=86210 skips adding (3, 86210)
        2022-01-09 17:30:58.732994 pid=86208 pops (4, 0)
        2022-01-09 17:30:58.733451 pid='' pull() starts
        2022-01-09 17:30:58.734054 pid='' pull() finishes
        2022-01-09 17:30:58.734294 pid=86208 queries {0: 0, 1: 0, 2: 0, 3: 0, 5: 0, 6: 0, 7: 0}
        2022-01-09 17:30:58.734578 pid='' pull() starts
        2022-01-09 17:30:58.735269 pid='' pull() finishes
        2022-01-09 17:30:58.735461 pid=86208 queries {0: 0, 1: 0, 2: 0, 3: 0, 5: 0, 6: 0, 7: 0}
        2022-01-09 17:30:58.735788 pid='' pull() starts
        2022-01-09 17:30:58.736290 pid='' pull() finishes
        2022-01-09 17:30:58.736453 pid=86208 skips adding (5, 86208)
        2022-01-09 17:30:58.782641 pid='' pull() starts
        2022-01-09 17:30:58.783194 pid='' pull() finishes
        2022-01-09 17:30:58.783327 pid=86206 queries {0: 0, 1: 0, 2: 0, 3: 0, 5: 0, 6: 0, 7: 0}
        2022-01-09 17:30:58.801753 pid=86206 pops (3, 0)
        2022-01-09 17:30:58.801838 pid='' pull() starts
        2022-01-09 17:30:58.801999 pid='' pull() starts
        2022-01-09 17:30:58.802542 pid='' pull() finishes
        2022-01-09 17:30:58.802581 pid='' pull() finishes
        2022-01-09 17:30:58.802755 pid=86210 queries {0: 0, 1: 0, 2: 0, 5: 0, 6: 0, 7: 0}
        2022-01-09 17:30:58.802776 pid=86206 queries {0: 0, 1: 0, 2: 0, 5: 0, 6: 0, 7: 0}
        2022-01-09 17:30:58.802946 pid='' pull() starts
        2022-01-09 17:30:58.803253 pid='' pull() waits
        2022-01-09 17:30:58.803653 pid=86210 pops (6, 0)
        2022-01-09 17:30:58.803857 pid='' pull() starts
        2022-01-09 17:30:58.804336 pid='' pull() finishes
        2022-01-09 17:30:58.804601 pid=86210 queries {0: 0, 1: 0, 2: 0, 5: 0, 7: 0}
        2022-01-09 17:30:58.804806 pid='' pull() starts
        2022-01-09 17:30:58.805351 pid='' pull() finishes
        2022-01-09 17:30:58.805567 pid=86210 queries {0: 0, 1: 0, 2: 0, 5: 0, 7: 0}
        2022-01-09 17:30:58.805759 pid='' pull() starts
        2022-01-09 17:30:58.806429 pid='' pull() finishes
        2022-01-09 17:30:58.806618 pid=86210 skips adding (2, 86210)
        2022-01-09 17:30:58.836964 pid='' pull() starts
        2022-01-09 17:30:58.837594 pid='' pull() finishes
        2022-01-09 17:30:58.837812 pid=86208 queries {0: 0, 1: 0, 2: 0, 5: 0, 7: 0}
        2022-01-09 17:30:58.838680 pid=86208 pops (1, 0)
        2022-01-09 17:30:58.838836 pid='' pull() starts
        2022-01-09 17:30:58.839340 pid='' pull() finishes
        2022-01-09 17:30:58.839486 pid=86208 queries {0: 0, 2: 0, 5: 0, 7: 0}
        2022-01-09 17:30:58.839646 pid='' pull() starts
        2022-01-09 17:30:58.840098 pid='' pull() finishes
        2022-01-09 17:30:58.840352 pid=86208 queries {0: 0, 2: 0, 5: 0, 7: 0}
        2022-01-09 17:30:58.840578 pid='' pull() starts
        2022-01-09 17:30:58.841152 pid='' pull() finishes
        2022-01-09 17:30:58.841362 pid=86208 adds (1, 86208)
        2022-01-09 17:30:58.841579 pid='' pull() starts
        2022-01-09 17:30:58.842156 pid='' pull() finishes
        2022-01-09 17:30:58.842383 pid='' push() starts
        2022-01-09 17:30:58.907055 pid='' pull() starts
        2022-01-09 17:30:58.907453 pid='' pull() waits
        2022-01-09 17:30:59.037966 pid='' pull() waits
        2022-01-09 17:30:59.226786 pid=86207 pop() waits
        2022-01-09 17:30:59.265102 pid=86209 pop() waits
        2022-01-09 17:30:59.269585 pid=86207 pop() waits
        2022-01-09 17:30:59.595210 pid='' pull() waits
        2022-01-09 17:30:59.639601 pid='' pull() waits
        2022-01-09 17:30:59.798789 pid=86209 pop() waits
        2022-01-09 17:30:59.841953 pid=86207 pop() waits
        2022-01-09 17:30:59.848214 pid='' push() finishes
        2022-01-09 17:30:59.948571 pid='' pull() starts
        2022-01-09 17:30:59.949571 pid='' pull() finishes
        2022-01-09 17:30:59.949874 pid=86208 queries {0: 0, 2: 0, 5: 0, 7: 0, 1: 86208}
        2022-01-09 17:30:59.951450 pid=86208 pops (1, 86208)
        2022-01-09 17:30:59.951719 pid='' pull() starts
        2022-01-09 17:30:59.952327 pid='' pull() finishes
        2022-01-09 17:30:59.952568 pid=86208 queries {0: 0, 2: 0, 5: 0, 7: 0}
        2022-01-09 17:30:59.952729 pid='' pull() starts
        2022-01-09 17:30:59.953134 pid='' pull() finishes
        2022-01-09 17:30:59.953292 pid=86208 queries {0: 0, 2: 0, 5: 0, 7: 0}
        2022-01-09 17:30:59.953475 pid='' pull() starts
        2022-01-09 17:30:59.953965 pid='' pull() finishes
        2022-01-09 17:30:59.954109 pid=86208 skips adding (5, 86208)
        2022-01-09 17:31:00.054682 pid='' pull() starts
        2022-01-09 17:31:00.055335 pid='' pull() finishes
        2022-01-09 17:31:00.055550 pid=86208 queries {0: 0, 2: 0, 5: 0, 7: 0}
        2022-01-09 17:31:00.062649 pid=86208 pops (7, 0)
        2022-01-09 17:31:00.062860 pid='' pull() starts
        2022-01-09 17:31:00.063355 pid='' pull() finishes
        2022-01-09 17:31:00.063639 pid=86208 queries {0: 0, 2: 0, 5: 0}
        2022-01-09 17:31:00.063874 pid='' pull() starts
        2022-01-09 17:31:00.064326 pid='' pull() finishes
        2022-01-09 17:31:00.064563 pid=86208 queries {0: 0, 2: 0, 5: 0}
        2022-01-09 17:31:00.064768 pid='' pull() starts
        2022-01-09 17:31:00.065188 pid='' pull() finishes
        2022-01-09 17:31:00.065442 pid=86208 skips adding (0, 86208)
        2022-01-09 17:31:00.070426 pid=86207 pops (0, 0)
        2022-01-09 17:31:00.070625 pid='' pull() starts
        2022-01-09 17:31:00.071059 pid='' pull() finishes
        2022-01-09 17:31:00.071344 pid=86207 queries {2: 0, 5: 0}
        2022-01-09 17:31:00.071658 pid='' pull() starts
        2022-01-09 17:31:00.072136 pid='' pull() finishes
        2022-01-09 17:31:00.072289 pid=86207 queries {2: 0, 5: 0}
        2022-01-09 17:31:00.072549 pid='' pull() starts
        2022-01-09 17:31:00.073131 pid='' pull() finishes
        2022-01-09 17:31:00.073290 pid=86207 adds (1, 86207)
        2022-01-09 17:31:00.073624 pid='' pull() starts
        2022-01-09 17:31:00.074200 pid='' pull() finishes
        2022-01-09 17:31:00.074415 pid='' push() starts
        2022-01-09 17:31:00.138215 pid='' pull() waits
        2022-01-09 17:31:00.167968 pid='' pull() starts
        2022-01-09 17:31:00.168645 pid='' pull() waits
        2022-01-09 17:31:00.296960 pid='' pull() waits
        2022-01-09 17:31:00.363006 pid='' pull() waits
        2022-01-09 17:31:00.562431 pid=86209 pop() waits
        2022-01-09 17:31:00.712908 pid=86209 pop() waits
        2022-01-09 17:31:00.779733 pid='' pull() waits
        2022-01-09 17:31:00.951025 pid='' pull() waits
        2022-01-09 17:31:01.048525 pid='' pull() waits
        2022-01-09 17:31:01.062873 pid='' pull() waits
        2022-01-09 17:31:01.078476 pid='' push() finishes
        2022-01-09 17:31:01.181897 pid='' pull() starts
        2022-01-09 17:31:01.182484 pid='' pull() finishes
        2022-01-09 17:31:01.182631 pid=86207 queries {2: 0, 5: 0, 1: 86207}
        2022-01-09 17:31:01.214538 pid=86207 pops (1, 86207)
        2022-01-09 17:31:01.214821 pid='' pull() starts
        2022-01-09 17:31:01.215420 pid='' pull() finishes
        2022-01-09 17:31:01.215621 pid=86207 queries {2: 0, 5: 0}
        2022-01-09 17:31:01.215813 pid='' pull() starts
        2022-01-09 17:31:01.216387 pid='' pull() finishes
        2022-01-09 17:31:01.216537 pid=86207 queries {2: 0, 5: 0}
        2022-01-09 17:31:01.216682 pid='' pull() starts
        2022-01-09 17:31:01.217374 pid='' pull() finishes
        2022-01-09 17:31:01.217636 pid=86207 adds (0, 86207)
        2022-01-09 17:31:01.217855 pid='' pull() starts
        2022-01-09 17:31:01.218353 pid='' pull() finishes
        2022-01-09 17:31:01.218555 pid='' push() starts
        2022-01-09 17:31:01.231934 pid='' pull() waits
        2022-01-09 17:31:01.237693 pid='' pull() waits
        2022-01-09 17:31:01.306986 pid='' pull() waits
        2022-01-09 17:31:01.556665 pid='' pull() waits
        2022-01-09 17:31:01.709129 pid=86209 pop() waits
        2022-01-09 17:31:01.764082 pid='' pull() waits
        2022-01-09 17:31:01.912714 pid='' pull() waits
        2022-01-09 17:31:02.140413 pid='' pull() waits
        2022-01-09 17:31:02.219496 pid='' push() finishes
        2022-01-09 17:31:02.232213 pid=86209 pops (5, 0)
        2022-01-09 17:31:02.232464 pid='' pull() starts
        2022-01-09 17:31:02.232913 pid='' pull() finishes
        2022-01-09 17:31:02.233168 pid=86209 queries {2: 0, 0: 86207}
        2022-01-09 17:31:02.233394 pid='' pull() starts
        2022-01-09 17:31:02.233867 pid='' pull() finishes
        2022-01-09 17:31:02.234052 pid=86209 queries {2: 0, 0: 86207}
        2022-01-09 17:31:02.234305 pid='' pull() starts
        2022-01-09 17:31:02.234852 pid='' pull() finishes
        2022-01-09 17:31:02.235021 pid=86209 adds (1, 86209)
        2022-01-09 17:31:02.235210 pid='' pull() starts
        2022-01-09 17:31:02.235663 pid='' pull() finishes
        2022-01-09 17:31:02.235835 pid='' push() starts
        2022-01-09 17:31:02.323066 pid='' pull() starts
        2022-01-09 17:31:02.323460 pid='' pull() waits
        2022-01-09 17:31:02.412070 pid='' pull() waits

    """
    from pathlib import Path
    cache_file = Path('./shared_dict.pickle')  # to work properly in multiprocessing, instance member variables (cache_file, dictionary, verbose) has to be declared as a class member variable
    dictionary = dict()
    verbose = False

    def __init__(self, cache_file=Path('./shared_dict.pickle'), dictionary:dict=dict(), pickle_protocol:int=4, verbose:bool=False):
        """
        :param cache_file: str or Path. file to store the dict on disk.
        :param dictionary: dict. Initial key-value paired dictionary.
        :param pickle_protocol: int. protocol to save pickle
        :param verbose: bool. whether to print verbose information
        """
        from pathlib import Path
        self.pickle_protocol = pickle_protocol
        self.cache_file = Path(cache_file)
        self.busy_flag = self.cache_file.with_suffix('.busy')
        self.busy_flag.unlink(missing_ok=True)  # clear flag file
        self.dictionary = dictionary
        self.verbose = verbose
        if self.verbose:
            self.log('multiprocessing_shared_dict v11')
        self.push()

    def __setitem__(self, key, value):
        self.pull()
        self.dictionary[key] = value
        self.push()
        
    def __getitem__(self, key):
        self.pull()
        return self.dictionary[key]
    
    def __delitem__(self, key):
        self.pull()
        del self.dictionary[key]
        self.push()
        
    def __iter__(self):
        self.pull()
        return iter(self.dictionary)
    
    def __len__(self):
        self.pull()
        return len(self.dictionary)
    
    def __contains__(self, key):
        self.pull()
        return key in self.dictionary

    def __str__(self):
        self.pull()
        return str(self.dictionary)
    
    def pull(self, pid=''):
        import pandas
        import time
        import random
        if self.verbose:
            self.log('pull() starts', pid)
        while self.busy_flag.is_file():  # check if other process is blocking
            if self.verbose:
                self.log('pull() waits', pid)
            time.sleep(random.uniform(0, 1))
        self.dictionary = pandas.read_pickle(self.cache_file)
        if self.verbose:
            self.log('pull() finishes', pid)
    
    def push(self, pid=''):
        import pandas
        import time
        import random
        if self.verbose:
            self.log('push() starts', pid=pid)
        while True:
            try:
                self.busy_flag.touch(exist_ok=False)  # prevents other process to visit cache_file 
                break
            except FileExistsError:  # check if other process is blocking
                if self.verbose:
                    self.log('push() waits', pid=pid)
                time.sleep(random.uniform(0, 1))
        pandas.to_pickle(self.dictionary, self.cache_file, protocol=self.pickle_protocol)
        if self.verbose:
            time.sleep(1)
        self.busy_flag.unlink(missing_ok=False)  # release other process to visit cache_file 
        if self.verbose:
            self.log('push() finishes', pid=pid)

    def pop(self, pid='', random:bool=False):
        """
        :param random: bool. return a random item if True. return the first item if False.
        """
        import pandas
        import time
        import random
        while True:
            try:
                self.busy_flag.touch(exist_ok=False)  # prevents other process to visit cache_file 
                break
            except FileExistsError:  # check if other process is blocking
                if self.verbose:
                    self.log('pop() waits', pid=pid)
                time.sleep(random.uniform(0, 1))
        self.dictionary = pandas.read_pickle(self.cache_file)
        if 0 == len(self.dictionary):
            raise ValueError('Pop from an empty dict.')
        keys = list(self.dictionary.keys())
        if random:
            import random
            key = random.SystemRandom().choice(keys)  # pop up a random item
        else:
            key = keys[0]  # pop up the first item
        value = self.dictionary.pop(key)
        pandas.to_pickle(self.dictionary, self.cache_file, protocol=self.pickle_protocol)
        self.busy_flag.unlink(missing_ok=False)  # release other process to visit cache_file 
        return key, value

    @staticmethod
    def log(message, pid=''):
        import datetime
        print(f'{datetime.datetime.now():%Y-%m-%d %H:%M:%S.%f} pid={pid} {message}\n')
# multiprocessing_shared_dict()

def filter_out_similar_text(texts, similarity_threshold=0.8, verbose=False, logger=None):
    """ input a list of text. remove the ones that are similar to others. return the filtered list.
    first developed on 16 Feb 2022.
    :param texts: list or pandas.Series of str.
    :param similarity_threshold: float. a text will be filtered out if its similarity with any text beyond this threshold. For each group of similar texts, we keep one.
    :return: list or pandas.Series of str. filtered texts.
    :sample:
    
        texts = [
                'Dear tweeted about Kyle Rittenhouse killing 2 and wounding another in Kenosha, Wisconsin.Why haven\'t you tweeted about Darrell Brooks, Jr. killing 6 and wounding 61 others in Waukesha, Wisconsin?',
                'princeton university harvard university yale university',
                'go to princeton university harvard university yale university',
                'Sexual violence on men & boys by armed soldiers, carries deep social stigma & impedes reporting or seeking out health servic',
                'RT:// Sexual violence on men & boys by armed, carries deep social stigma & impedes reporting or seeking out health servic',
                'Ashli Babbit is a perfect example of how the right tries to justify things    She climbed through a barricade through a broken window wearing a backpack into an area that had an armed guard protecting high level politicians . And you ask why she was shoot .',
                'RT://Ashli Babbit is a perfect example of how the right tries to justify things    She climbed through a barricade through a broken window wearing a backpack into an area that had an armed guard protecting high level politicians . And you ask why she was shoot .',
                'RT://RT://Ashli Babbit is a perfect example of how the right tries to justify things    She climbed through a barricade through a broken window wearing a backpack into an area that had an armed guard protecting high level politicians . And you ask why she was shoot .',    
            ]
        filter_out_similar_text(texts, verbose=True)
        
        distance = 
                                                text 	dist to anchor_a 	dist to anchor_b
            0 	Dear tweeted about Kyle Rittenhouse killing 2 ... 	147 	203
            1 	princeton university harvard university yale u... 	94 	230
            2 	go to princeton university harvard university ... 	93 	227
            3 	Sexual violence on men & boys by armed soldier... 	15 	204
            4 	RT:// Sexual violence on men & boys by armed, ... 	0 	201
            5 	Ashli Babbit is a perfect example of how the r... 	197 	10
            6 	RT://Ashli Babbit is a perfect example of how ... 	197 	5
            7 	RT://RT://Ashli Babbit is a perfect example of... 	201 	0
    
        binning: [5 6 7]
        filter out: [5 6]

        binning: [1 2]
        filter out: [1]

        binning: [3 4]
        filter out: [3]

        binning: [0]
        filter out: []
        
        duplicate_tweets = [1, 3, 5, 6]
        
        return:
        ["Dear tweeted about Kyle Rittenhouse killing 2 and wounding another in Kenosha, Wisconsin.Why haven't you tweeted about Darrell Brooks, Jr. killing 6 and wounding 61 others in Waukesha, Wisconsin?",
        'go to princeton university harvard university yale university',
        'RT:// Sexual violence on men & boys by armed, carries deep social stigma & impedes reporting or seeking out health servic',
        'RT://RT://Ashli Babbit is a perfect example of how the right tries to justify things    She climbed through a barricade through a broken window wearing a backpack into an area that had an armed guard protecting high level politicians . And you ask why she was shoot .']
            
    """
    import math
    import pandas
    from polyleven import levenshtein  # conda install -c conda-forge polyleven
    if logger is None:
        logger = prepare_logger(f'filter_out_similar_text()')
    logger.info(f'receive {len(texts):,} texts:\n{texts[:10]}. \nsimilarity_threshold={similarity_threshold}')

    # construct a pandas Series of input texts
    if isinstance(texts, list):
        text_series = pandas.Series(texts, index=range(len(texts)))
    elif isinstance(texts, pandas.Series):
        text_series = texts.copy(deep=True)
        text_series = text_series.loc[~text_series.index.duplicated(keep='first')]  # remove series items with duplicate id

    # calculate distance from every text to two selected anchor text
    logger.info('calculate distance from every text to two selected anchor text')
    distance = pandas.DataFrame(columns=['text', 'dist to anchor_a', 'dist to anchor_b'])
    distance['text'] = text_series
    # randomly pick a tweet as the first anchor. calculate its distance to all other tweets
    anchor_a_index = distance.sample(n=1).index[0]
    anchor_a_text = distance.loc[anchor_a_index, 'text']
    logger.info(f'randomly pick a tweet as the first anchor. calculate its distance to all other tweets: id={anchor_a_index}, text={anchor_a_text}')
    distance['dist to anchor_a'] = numpy.array([levenshtein(anchor_a_text, text) for text in distance['text']]) + numpy.random.rand(len(distance))  # to avoid degenerate, add a small perturbation to each distance. otherwise we may have huge bins because many examples are of exactly the same distance
    # then pick a tweet that is farthest from the first anchor. this is the second anchor. calculate its distance to all other tweets
    anchor_b_index = distance['dist to anchor_a'].idxmax()
    anchor_b_text = distance.loc[anchor_b_index, 'text']
    logger.info(f'then pick a tweet that is farthest from the first anchor. this is the second anchor. calculate its distance to all other tweets: id={anchor_b_index}, text={anchor_b_text}')
    distance['dist to anchor_b'] = numpy.array([levenshtein(anchor_b_text, text) for text in distance['text']]) + numpy.random.rand(len(distance))  # to avoid degenerate, add a small perturbation to each distance. otherwise we may have huge bins because many examples are of exactly the same distance
    if verbose:
        logger.info(distance)

    # binning the whole list into a collection of small bins. this reduces the computational time of quadratic comparison
    duplicate_tweets = []  # index of tweets that will be filtered out
    # num_bins = math.ceil(math.log(len(text_series), 2))
    num_bins = math.ceil(math.sqrt(len(text_series) / 512))  # every bin has ~ 512 examples
    distance['groupby dist to anchor_a'] = pandas.qcut(distance['dist to anchor_a'], num_bins, duplicates='drop')  # binning with distance to anchor_a
    distance['groupby dist to anchor_b'] = pandas.qcut(distance['dist to anchor_b'], num_bins, duplicates='drop')  # binning with distance to anchor_b
    logger.info(f'num_bins = {num_bins * num_bins:,}')

    # scan every bin
    start_time = datetime.datetime.now()
    current_progress = 0
    for (_,_), subtable in distance.groupby(['groupby dist to anchor_a', 'groupby dist to anchor_b']):
        # report progress
        current_progress += 1
        if 0 == current_progress % 10:
            estimate_finish_time(logger, start_time, current_progress = current_progress, target = num_bins*num_bins)
        if verbose:
            logger.info(f'bin size = {len(subtable):,}: {subtable.index.values[:10]}')

        # control too large bins. if a bin is larger than 1,000 examples, sample 1,000
        if len(subtable) > 1000:
            subtable = subtable.sample(n=1000, replace=False)

        # check subtable of this bin
        subtable_dist_matrix = pandas.DataFrame(index=subtable.index, columns=subtable.index)  # calculate text-text similarity within this subtable
        for pivot1, index1 in enumerate(subtable.index):
            for pivot2, index2 in enumerate(subtable.iloc[pivot1+1:].index):
                subtable_dist_matrix.loc[index1, index2] = levenshtein(subtable.loc[index1, 'text'], subtable.loc[index2, 'text'])
        subtable_similarity_matrix = 1 - subtable_dist_matrix / subtable['text'].str.len().mean()  # subtable_similarity_matrix > 0.9
        duplicates = subtable_similarity_matrix.index[(subtable_similarity_matrix > similarity_threshold).values.nonzero()[0]].unique()  # find (index1, index2) that leads to high similarity. due to symmetry, we remove the smaller one [index1]. duplicates = [11, 16]
        duplicate_tweets.extend(duplicates)
        if verbose:
            logger.info(f'filter out {len(duplicates):,}: {duplicates.values[:10]}')
        

    # filter out
    duplicate_tweets = list(set(duplicate_tweets))
    logger.info(f'duplicate_tweets: {duplicate_tweets[:100]}')
    logger.info(f'filter out {len(duplicate_tweets):,} similar tweets')
    selector = numpy.isin(element=text_series.index, test_elements=duplicate_tweets, assume_unique=True)  # array of boolean
    text_series = text_series.loc[~selector]
    logger.info(f'return {len(text_series):,} tweets')
    # text_series = text_series[~text_series.index.isin(duplicate_tweets)]

    # return
    if isinstance(texts, list):
        return text_series.tolist()
    elif isinstance(texts, pandas.Series):
        return text_series
# filter_out_similar_text()

def find_nearest_neighbors(table, var1_name, var1_value, var2_name, var2_value, max_distance_allowed=None):
    """ find nearest neighbors with manhattan distance on specified two dimensions
    :param table: pandas.DataFrame
    :param var1_name: str. must be a column of [table]
    :param var1_value: any value that is comparable
    :param var2_name: str. must be a column of [table]
    :param var2_value: any value that is comparable
    :param max_distance_allowed: float or None. If specified, we will return None if the found nearest neighbors are farther than this threshold
    :return: pandas.DataFrame. subset of [table] including all the nearest neighbors. Or None if fail to find.
    :sample:
        table = pandas.DataFrame(
            data=[[1,2,30,40], [2,1,50,60], [5,5,100,100], [2,1,60,70]],
            columns=['a', 'b', 'c', 'd'],
            index=range(4),
        )
        print(table)
        #    a  b    c    d
        # 0  1  2   30   40
        # 1  2  1   50   60
        # 2  5  5  100  100
        # 3  2  1   60   70
        target_row = 0
        print(find_nearest_neighbors(table=table.loc[table.index!=0],   # exclude itself
                         var1_name='a', 
                         var1_value=table.loc[target_row, 'a'], 
                         var2_name='b', 
                         var2_value=table.loc[target_row, 'b'], 
                         max_distance_allowed=None))
        #    a  b   c   d
        # 1  2  1  50  60
        # 3  2  1  60  70
        print(find_nearest_neighbors(table=table.loc[table.index!=0],   # exclude itself
                         var1_name='a', 
                         var1_value=table.loc[target_row, 'a'], 
                         var2_name='b', 
                         var2_value=table.loc[target_row, 'b'], 
                         max_distance_allowed=1))
        # None
    """
    candidate_distance = pandas.Series(
        data=(table[var1_name] - var1_value).abs() + (table[var2_name] - var2_value).abs(), # Manhattan distance    
        index=table.index)
    min_distance = candidate_distance.min()
    if (max_distance_allowed is not None) and (min_distance > max_distance_allowed):
        return None
    nearest_neighbors = table.loc[candidate_distance[candidate_distance == min_distance].index]  # collect all maxima if multiple
    return nearest_neighbors
# find_nearest_neighbors()

def unzip(zip_filename, decompressed_folder, format='infer', logger=None):
    """
    :param format: 'infer', '7z', 'tar.gz', 'plain'
    """
    if logger is None:
        logger = prepare_logger('unzip()')
    if 'infer' == format:
        if '.7z' == zip_filename.suffix:
            format = '7z'
        elif zip_filename.name.endswith('.tar.gz'):
            format = 'tar.gz'
        elif '.ok' == zip_filename.suffix:
            format = 'plain'
        else:
            logger.error(f'Unsupported compress file format: [{zip_filename}]')
            raise ValueError(f'Unsupported compress file format: [{zip_filename}]')

    if '7z' == format:
        import py7zr
        logger.info(f'use 7z to unzip [{zip_filename}]')
        zipfile = py7zr.SevenZipFile(zip_filename, mode='r')
        # check if this zip file has already been unzipped
        decompressed_file = Path(decompressed_folder) / zipfile.getnames()[0]  # check the first file in this zip
        if decompressed_file.is_file():
            logger.info(f'skip {decompressed_file}')
        else:
            zipfile.extractall(decompressed_folder)
            logger.info(zip_filename, 'done')
            logger.info(f'finish unzipping [{zip_filename}] to [{decompressed_file}].')

    elif 'tar.gz' == format:
        import tarfile
        file = tarfile.open(zip_filename)
        file.extractall(decompressed_folder)
        file.close()

    elif 'plain' == format:
        # create a symlink
        (decompressed_folder / zip_filename.name).symlink_to(zip_filename)

    else:
        logger.error(f'Unsupported compress file format: [{zip_filename}]')
        raise ValueError(f'Unsupported compress file format: [{zip_filename}]')
# unzip()

def me(x):
    """ identity function """
    return x

# 2022-06-05 plan a series of parallel experiments
def planner(scanning_dimensions:dict={'number': [1,2,3], 'string': ['a', 'b', 'c']},
            nonscanning_dimensions:list=['extra_attribute1', 'extra_attribute2'],
            hasher=dict_hash):
    """ 
    :example:
        >>> planner()

     	    number 	string 	extra_attribute1 	extra_attribute2 	identifier 	filled
        0 	1 	a 	NaN 	NaN 	4549 	False
        1 	1 	b 	NaN 	NaN 	3799 	False
        2 	1 	c 	NaN 	NaN 	7598 	False
        3 	2 	a 	NaN 	NaN 	7590 	False
        4 	2 	b 	NaN 	NaN 	6038 	False
        5 	2 	c 	NaN 	NaN 	4371 	False
        6 	3 	a 	NaN 	NaN 	594 	False
        7 	3 	b 	NaN 	NaN 	898 	False
        8 	3 	c 	NaN 	NaN 	1093 	False
    """
    import pandas
    assert 0 < len(scanning_dimensions)
    table = pandas.DataFrame(index=pandas.MultiIndex.from_product([
            scanning_dimensions[dimension]
            for dimension in scanning_dimensions.keys()
        ], names=scanning_dimensions.keys()),
        columns=nonscanning_dimensions,
    ).reset_index()
    table['identifier'] = [hasher(row) for _, row in table[scanning_dimensions.keys()].iterrows()]
    table['filled'] = False
    return table
# planner()

# 2022-06-15 decide a file is empty
def file_empty(filename):
    filename = Path(filename)
    suffix = filename.suffix
    if suffix in ['.csv', '.txt']:
        return 0 == filename.stat().st_size
    elif '.gz' == suffix:
        # thanks to https://stackoverflow.com/questions/37874936/how-to-check-empty-gzip-file-in-python
        import gzip
        with gzip.open(filename, 'rb') as f:
            return 0 == f.seek(0, whence=2)
    elif suffix in ['.pickle', '.pickle4']:
        return 0 == len(pandas.read_pickle(filename))

# 2022-08-03 prepare logarithmic bins
def logbins(max_value, nbins=21, bin_zero=True, bin_one=True):
    """ prepare (pseudo) log bins given the inclusive max value. prepare for pandas.cut which uses half invertals (,]
    :param max_value: number
    :param nbins: int. number of bins (approximately)
    :param bin_zero: require a separate bin for zeros
    :param bin_one: require a separate bin for ones
    :examples:
    >>> logbins(max_value=1000, nbins=21, bin_zero=True, bin_one=True)
    [-0.01, 0.99, 1.99, 3, 4, 7, 11, 16, 25, 39, 60, 92, 141, 216, 332, 508, 777, 1190, 1822, 2789, 4268, 6533, 10000]
    >>> logbins(max_value=1000, nbins=21, bin_zero=True, bin_one=False)
    [-0.01, 0.99, 2, 4, 6, 10, 15, 25, 40, 63, 100, 159, 252, 399, 632, 1002, 1588, 2515, 3985, 6312, 10000]
    >>> logbins(max_value=1000, nbins=21, bin_zero=False, bin_one=False)
    [0.01, 1, 2, 4, 9, 17, 32, 61, 116, 220, 416, 786, 1484, 2803, 5294, 10000]
    """
    if bin_zero and bin_one:
        heading_bins = [-0.01, 0.99, 1.99]
    elif bin_zero:
        heading_bins = [-0.01, 0.99]
    else:
        heading_bins = [0.01]
    return numpy.concatenate((heading_bins, sorted(set(numpy.logspace(numpy.log10(max(heading_bins)+0.02), numpy.log10(max_value)+1, nbins).astype(int)))[1:] ))
# logbins()

# 2022-08-03 add a level to pandas index
def append_index_level(table, index_value, index_name='', heading=True):
    """ add a level to pandas index
    :param table: pandas.DataFrame
    :param index_value: single value
    :param index_name: str
    :param heading: bool. whether the new level should appear ahead of all existing index levels
    :example:
        import pandas
        import numpy
        table = pandas.DataFrame(data=numpy.random.randint(0, 10, (3,5))).set_index([0,1,2])
        append_index_level(table=table, index_value='a', index_name='new', heading=False)
                        3 	4
        0 	1 	2 	new 		
        2 	4 	2 	a 	8 	5
            0 	1 	a 	6 	3
        9 	0 	8 	a 	2 	1
        append_index_level(table=table, index_value='a', index_name='new')
                        3 	4
        new 0 	1 	2 		
        a 	1 	4 	8 	4 	8
            6 	7 	7 	8 	9
            0 	5 	6 	4 	3
    """
    table = table.copy()
    table[index_name] = index_value
    if heading:
        return table.set_index(index_name, append=True).reorder_levels([index_name] + list(table.index.names))
    else:
        return table.set_index(index_name, append=True)
# append_index_level()

# 2022-10-22 make log bins for popularity, and convert such intervals to single values for visualization
def logbins_encoder(max_value=10000, nbins=10):
    """ generate a list of logarithmically spanned edges like [-0.01, 0.99, 1.99, 5.13, 13.22, 34.09, 87.87, 226.5, 583.87,  1505.07,  3879.72, 10001]
    This ensures degree=0 and degree=1 nodes are counted.
    :sample:
        >>> numpy.set_printoptions(suppress=True, precision=2)
        >>> logbins_encoder(max_value=10000, nbins=10)
        [-0.01, 0.99, 1.99, 5.13, 13.22, 34.09, 87.87, 226.5, 583.87,  1505.07,  3879.72, 10001]
    """
    import numpy
    return numpy.concatenate(([-0.01, 0.99], numpy.logspace(numpy.log10(1.99), numpy.log10(max_value+1), nbins)))  
# logbins_encoder()

def logbins_decoder(intervals=[pandas.Interval(-0.01, 0.99), pandas.Interval(0.99, 1.99), pandas.Interval(1.99, 5.13), pandas.Interval(5.13, 13.22)]):
    """ decode a list of pandas.Interval generated by logarithmically spanned edges like [-0.01, 0.99, 1.99, 5.13, 13.22, 34.09, 87.87, 226.5, 583.87,  1505.07,  3879.72, 10001]
    return a list of representative values of corresponding intervals
    :sample: 
        >>> logbins_decoder(intervals=[pandas.Interval(-0.01, 0.99), pandas.Interval(0.99, 1.99), pandas.Interval(1.99, 5.13), pandas.Interval(5.13, 13.22)])
        [0.0, 1.0, 3.5, 9.5]
    """
    import numpy
    return [0.5 * (numpy.ceil(interval.left) + numpy.floor(interval.right)) for interval in intervals]  # [(-0.01, 0.99), (0.99, 1.99), (1.99, 3.45), ...] -> [0, 1, 2.5, ...]
# logbins_decoder()

class ordinalize():
    """ input a list of keys (string, large int, etc) and convert them to a list of continuous ordinal numbers. Added on 18 Nov 2022.
    :param fromkeys: a list of keys to initialize.
    
    ordinalize.encode()
        convert a key to an integer, or a list of keys to a list of integers. if not exists, add it.
        
    ordinalize.decode()
        convert an integer to a key, or a list of integers to a list of keys. if not exists, throw exception.
        
    ordinalize.count()
        return the dictionary size
        
    :sample:
        >>> ordinalized_users = ordinalize(fromkeys=['a', 'b', 'c', 'd'])
        >>> ordinalized_users.encode(['d','e','f'])
        >>> ordinalized_users.encode('e'), ordinalized_users.decode(4)
        (4, 'e')
        >>> ordinalized_users.encode(['e', 'f', 'g']), ordinalized_users.decode([4, 5, 6])
        ([4, 5, 6], ['e', 'f', 'g'])
    """
    def __init__(self, fromkeys=[]):
        self.key2num = {key: num for (num, key) in enumerate(fromkeys)}
        self.num2key = {num: key for (key, num) in self.key2num.items()}
        
    def encode(self, key) -> int:
        if isinstance(key, list) or isinstance(key, tuple) or isinstance(key, numpy.ndarray):
            return [self.encode(single_key) for single_key in key]
        else:
            if key not in self.key2num:
                num = self.count()
                self.key2num[key] = num
                self.num2key[num] = key
            return self.key2num[key]
        
    def decode(self, num:int):
        if isinstance(num, list) or isinstance(num, tuple) or isinstance(num, numpy.ndarray):
            return [self.decode(single_num) for single_num in num]
        else:
            return self.num2key[num]
        
    def count(self):
        return len(self.key2num)
# ordinalize()

# 2022-12-11 probability mass function
def prob_mass(values, bins=10, return_bins=False):
    """ calculate probability mass function. normalized to sum 1.
    :param values: a list or array of numbers
    :param bins: int or list. note that the last element defines the right most edge.
    :param return_bins: bool. whether to return the bin edges.
    :return: a list of numbers, each of which is a probability [values] fall into a bin. optionally, return the bins as well.
    :sample:
        >>> prob_mass(values=[1,1,1,2,2,3], bins=[1,2,3,4])
        array([0.5       , 0.33333333, 0.16666667])
        >>> prob_mass(values=[1,1,1,2,2,3], bins=[1,2,3,4], return_bins=True)
        array([0.5       , 0.33333333, 0.16666667]), array([1, 2, 3, 4])
        >>> prob_mass(values=[1,1,1,2,2,3], bins=3, return_bins=True)
        (array([0.5       , 0.33333333, 0.16666667]), array([1.        , 1.66666667, 2.33333333, 3.        ]))
    """
    import numpy
    counts, bins = numpy.histogram(values, bins=bins, density=False)
    if return_bins:
        return counts / counts.sum(), bins
    else:
        return counts / counts.sum()
# prob_mass()

# 2022-12-30 print file with near parents
def near_path(file, parent_level=1):
    """ print a file with its nearest parents. useful when a full path is too long to display.
    sample:
        >>> near_path('/root/parent4/parent3/parent2/parent1/file.ok', parent_level=3)
        'parent3/parent2/parent1/file.ok'
    """
    file = Path(file)
    return '/'.join(str(file).split('/')[-parent_level-1:])
    # return '/'.join([file.parents[level].name for level in range(parent_level)][::-1] + [file.name])
# near_path()

# 2023-05-13 calculate nagative Laplacian given a list of neighbors
def calculate_negative_laplacian(ego, neighbor_list, num_users):
    """ given an ego user's neighbor list, return this ego's corresponding row of -L = Nabla^2 = D^{-1} A - I
    	if this ego has no neighbor, return an all-zero row, such that its Laplacian brings no difference between it and neighbors
        :param ego: int. index of ego user
        :param neighbor_list: list of int. indices of neighbors.
        :param num_users: int. total number of users.
        :return: scipy.sparse.csr_matrix of one row
            its i-th location is -1
            its neighbor locations are 1 / D
        :example:
            print(calculate_negative_laplacian(ego=0, neighbor_list=[1,3,5,7], num_users=8).todense())

            matrix([[-1.  ,  0.25,  0.  ,  0.25,  0.  ,  0.25,  0.  ,  0.25]])

            import numpy
            import pandas
            import scipy.sparse
            num_users = 5
            x = numpy.array([0,1,2,3,4], dtype=float)
            A = pandas.Series(dtype=object)
            A.loc[0] = [1,2,3,4]
            A.loc[1] = [2,3,4]
            A.loc[2] = [3,4]
            A.loc[3] = [2]
            A.loc[4] = [1,2]
            # negative laplacian for a single ego
            ego = 0
            negative_laplacian = calculate_negative_laplacian(ego=ego, neighbor_list=A[ego], num_users=num_users)
            print(f'negative Laplacian for ego {ego} =\n', negative_laplacian.todense())
            print(f'\Delta x[{ego}] = ', negative_laplacian.dot(x)[0])
            # negative laplacian whole matrix
            negative_laplacian = scipy.sparse.vstack([
                calculate_negative_laplacian(ego=ego, neighbor_list=A[ego], num_users=num_users)
                for ego in range(num_users)
            ]).tocsr()
            print('negative Laplacian =\n', negative_laplacian.todense())
            print('\Delta x = ', negative_laplacian.dot(x))

            
            negative Laplacian for ego 0 =
            [[-1.    0.25  0.25  0.25  0.25]]
            \Delta x[0] =  2.5
            negative Laplacian =
            [[-1.          0.25        0.25        0.25        0.25      ]
             [ 0.         -1.          0.33333333  0.33333333  0.33333333]
             [ 0.          0.         -1.          0.5         0.5       ]
             [ 0.          0.          1.         -1.          0.        ]
             [ 0.          0.5         0.5         0.         -1.        ]]
            \Delta x =  [ 2.5  2.   1.5 -1.  -2.5]
    """
    import numpy
    import scipy.sparse
    D = len(neighbor_list)  # out-degree of ego user, number of neighbors this ego user follows
    if 0 == D:
        return scipy.sparse.coo_matrix(numpy.zeros(shape=(1, num_users), dtype=float))
    return scipy.sparse.coo_matrix((
                numpy.append(numpy.repeat(1 / D, repeats=D), -1),  # data = (1/Di, 1/Di, ... , 1/Di, 1), the last one corresponding to the ego
                (
                    numpy.repeat(0, repeats=D+1),    # row coordinate is always 0, because this is a row vector
                    numpy.append(neighbor_list, ego)  # column coordinate is the neighbor index append ego index
                )
            ), shape=(1, num_users), dtype=float)
# calculate_negative_laplacian()

# 2023-08-02 write numbers to latex file
def dict2latex(numbers, latex_filename='numbers.tex'):
    r""" write a dict of key-value pairs to latex form for future citation 
    :sample:
        :input:
        dict2latex(numbers={'a': 100, 'b': '70%'})

        :output:
        % numbers.tex
        \usepackage{xspace}
        \newcommand{\A}{100\xspace}
        \newcommand{\B}{70\%\xspace}
    """
    import re
    from pathlib import Path
    with open(latex_filename, 'w') as writer:
        writer.write(f'% {Path(latex_filename).name}\n')  # write filename at the beginning
        writer.write('\\usepackage{xspace}\n')
        for key, value in numbers.items():
            key = ''.join([token.capitalize() for token in re.split('-|_| ', key)])
            value = str(value).replace('%', '\%')
            writer.write(f'\\newcommand{{\\{key}}}{{{value}\\xspace}}\n')    
# dict2latex()