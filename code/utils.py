import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))   # common.py (the project-free library) is a sibling in this release
from common import *   # project-free library

import datetime
import functools
import glob
import logging
import matplotlib.pyplot as plt
import numpy
import numpy as np
import pandas
import pandas as pd
import pickle
import platform
import warnings
from pathlib import Path


try:
    from warnings import deprecated  # Python 3.13+
except ImportError:
    # back compatibility for Python 3.12 or earlier. 16 Feb 2026.
    def deprecated(reason: str):
        """Decorator to mark a function as deprecated. Emits a DeprecationWarning on each call."""
        def decorator(func):
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                warnings.warn(f"{func.__name__} is deprecated: {reason}", DeprecationWarning, stacklevel=2)
                return func(*args, **kwargs)
            return wrapper
        return decorator



PAPERID_TYPE = numpy.int64  # openalex paper id. int64
LOCALID_TYPE = numpy.int32  # local zero-based continuous paper id in each community. int32

""" Sample OpenAlex data:

{'abstract_inverted_index': {'$0.7(2e^2/h)$,': [70],
                             '$0.7(2e^2/h)$.': [27],
                             '$B=0$.': [75],
                             '$\\mid': [49],
                             '$g$-factor': [47, 81],
                             '(1D)': [9],
                             '0.4$,': [53],
                             '1D': [35],
                             '=': [52],
                             'For': [60],
                             'GaAs.': [59],
                             'GaAs/AlGaAs': [13],
                             'In': [0, 28],
                             'The': [76],
                             'Zeeman': [38],
                             '\\mid': [51],
                             '``0.7': [90],
                             'a': [23],
                             'all': [33],
                             'an': [29],
                             'and': [40],
                             'are': [85],
                             'as': [20, 22, 82],
                             'at': [69, 74],
                             'ballistic': [18],
                             'bulk': [58],
                             'by': [94],
                             'channel': [44],
                             'clean': [7],
                             'close': [25, 54],
                             'conductance': [4],
                             'constrictions': [10],
                             'defined': [11],
                             'depopulated': [86],
                             'electron-electron': [95],
                             'enhancement': [78],
                             'field': [32],
                             'field,': [3],
                             'from': [66],
                             'g': [50],
                             'heterostructures': [14],
                             'in': [12, 41],
                             'in-plane': [30],
                             'indicating': [71],
                             'induced': [93],
                             'interactions.': [96],
                             'is': [48, 92],
                             'last': [62],
                             'limit': [45],
                             'magnetic': [2, 31],
                             'measured': [77],
                             'measurements': [5],
                             'of': [6, 57, 79],
                             'one-dimensional': [8],
                             'originates': [65],
                             'plateaux,': [19],
                             'polarization': [73],
                             'quantized': [17],
                             'show': [15, 37],
                             'spin': [72],
                             'spin-splitting': [64],
                             'splitting': [39],
                             'structure': [24, 68],
                             "structure''": [91],
                             'subband': [63],
                             'subbands': [36, 84],
                             'suggests': [87],
                             'that': [56, 88],
                             'the': [34, 42, 46, 61, 67, 80, 83, 89],
                             'to': [26, 55],
                             'twenty-six': [16],
                             'well': [21],
                             'wide': [43],
                             'zero': [1]},
 'apc_list': {'currency': 'USD',
              'provenance': 'doaj',
              'value': 3750,
              'value_usd': 3750},
 'apc_paid': None,
 'authors_count': 6,
 'authorships': [{'affiliations': [{'institution_ids': ['https://openalex.org/I4210107224'],
                                    'raw_affiliation_string': 'Cavendish '
                                                              'Laboratory, '
                                                              'Madingley Road, '
                                                              'Cambridge CB3 '
                                                              'OHE, United '
                                                              'Kingdom'}],
                  'author': {'display_name': 'K. J. Thomas',
                             'id': 'https://openalex.org/A5046108434',
                             'orcid': 'https://orcid.org/0000-0002-2731-2325'},
                  'author_position': 'first',
                  'countries': ['GB'],
                  'country_ids': ['https://openalex.org/countries/GB'],
                  'institutions': [{'country_code': 'GB',
                                    'country_id': 'https://openalex.org/countries/GB',
                                    'display_name': 'Cavendish Hospital',
                                    'id': 'https://openalex.org/I4210107224',
                                    'lineage': ['https://openalex.org/I4210107224',
                                                'https://openalex.org/I4210121323'],
                                    'ror': 'https://ror.org/01gnx5040',
                                    'type': 'healthcare',
                                    'type_id': 'https://openalex.org/institution-types/healthcare'}],
                  'is_corresponding': False,
                  'raw_affiliation_strings': ['Cavendish Laboratory, Madingley '
                                              'Road, Cambridge CB3 OHE, United '
                                              'Kingdom'],
                  'raw_author_name': 'K. J. Thomas'},
                 {'affiliations': [{'institution_ids': ['https://openalex.org/I4210107224'],
                                    'raw_affiliation_string': 'Cavendish '
                                                              'Laboratory, '
                                                              'Madingley Road, '
                                                              'Cambridge CB3 '
                                                              'OHE, United '
                                                              'Kingdom'}],
                  'author': {'display_name': 'J.E. Nicholls',
                             'id': 'https://openalex.org/A5073650847',
                             'orcid': 'https://orcid.org/0000-0001-5007-5228'},
                  'author_position': 'middle',
                  'countries': ['GB'],
                  'country_ids': ['https://openalex.org/countries/GB'],
                  'institutions': [{'country_code': 'GB',
                                    'country_id': 'https://openalex.org/countries/GB',
                                    'display_name': 'Cavendish Hospital',
                                    'id': 'https://openalex.org/I4210107224',
                                    'lineage': ['https://openalex.org/I4210107224',
                                                'https://openalex.org/I4210121323'],
                                    'ror': 'https://ror.org/01gnx5040',
                                    'type': 'healthcare',
                                    'type_id': 'https://openalex.org/institution-types/healthcare'}],
                  'is_corresponding': False,
                  'raw_affiliation_strings': ['Cavendish Laboratory, Madingley '
                                              'Road, Cambridge CB3 OHE, United '
                                              'Kingdom'],
                  'raw_author_name': 'J. T. Nicholls'},
                 {'affiliations': [{'institution_ids': ['https://openalex.org/I4210107224'],
                                    'raw_affiliation_string': 'Cavendish '
                                                              'Laboratory, '
                                                              'Madingley Road, '
                                                              'Cambridge CB3 '
                                                              'OHE, United '
                                                              'Kingdom'}],
                  'author': {'display_name': 'M. Y. Simmons',
                             'id': 'https://openalex.org/A5049405877',
                             'orcid': 'https://orcid.org/0000-0002-6422-5888'},
                  'author_position': 'middle',
                  'countries': ['GB'],
                  'country_ids': ['https://openalex.org/countries/GB'],
                  'institutions': [{'country_code': 'GB',
                                    'country_id': 'https://openalex.org/countries/GB',
                                    'display_name': 'Cavendish Hospital',
                                    'id': 'https://openalex.org/I4210107224',
                                    'lineage': ['https://openalex.org/I4210107224',
                                                'https://openalex.org/I4210121323'],
                                    'ror': 'https://ror.org/01gnx5040',
                                    'type': 'healthcare',
                                    'type_id': 'https://openalex.org/institution-types/healthcare'}],
                  'is_corresponding': False,
                  'raw_affiliation_strings': ['Cavendish Laboratory, Madingley '
                                              'Road, Cambridge CB3 OHE, United '
                                              'Kingdom'],
                  'raw_author_name': 'M. Y. Simmons'},
                 {'affiliations': [{'institution_ids': ['https://openalex.org/I4210107224'],
                                    'raw_affiliation_string': 'Cavendish '
                                                              'Laboratory, '
                                                              'Madingley Road, '
                                                              'Cambridge CB3 '
                                                              'OHE, United '
                                                              'Kingdom'}],
                  'author': {'display_name': 'M. Pepper',
                             'id': 'https://openalex.org/A5101648159',
                             'orcid': 'https://orcid.org/0000-0003-3052-5425'},
                  'author_position': 'middle',
                  'countries': ['GB'],
                  'country_ids': ['https://openalex.org/countries/GB'],
                  'institutions': [{'country_code': 'GB',
                                    'country_id': 'https://openalex.org/countries/GB',
                                    'display_name': 'Cavendish Hospital',
                                    'id': 'https://openalex.org/I4210107224',
                                    'lineage': ['https://openalex.org/I4210107224',
                                                'https://openalex.org/I4210121323'],
                                    'ror': 'https://ror.org/01gnx5040',
                                    'type': 'healthcare',
                                    'type_id': 'https://openalex.org/institution-types/healthcare'}],
                  'is_corresponding': False,
                  'raw_affiliation_strings': ['Cavendish Laboratory, Madingley '
                                              'Road, Cambridge CB3 OHE, United '
                                              'Kingdom'],
                  'raw_author_name': 'M. Pepper'},
                 {'affiliations': [{'institution_ids': ['https://openalex.org/I4210107224'],
                                    'raw_affiliation_string': 'Cavendish '
                                                              'Laboratory, '
                                                              'Madingley Road, '
                                                              'Cambridge CB3 '
                                                              'OHE, United '
                                                              'Kingdom'}],
                  'author': {'display_name': 'D. R. Mace',
                             'id': 'https://openalex.org/A5016906036',
                             'orcid': None},
                  'author_position': 'middle',
                  'countries': ['GB'],
                  'country_ids': ['https://openalex.org/countries/GB'],
                  'institutions': [{'country_code': 'GB',
                                    'country_id': 'https://openalex.org/countries/GB',
                                    'display_name': 'Cavendish Hospital',
                                    'id': 'https://openalex.org/I4210107224',
                                    'lineage': ['https://openalex.org/I4210107224',
                                                'https://openalex.org/I4210121323'],
                                    'ror': 'https://ror.org/01gnx5040',
                                    'type': 'healthcare',
                                    'type_id': 'https://openalex.org/institution-types/healthcare'}],
                  'is_corresponding': False,
                  'raw_affiliation_strings': ['Cavendish Laboratory, Madingley '
                                              'Road, Cambridge CB3 OHE, United '
                                              'Kingdom'],
                  'raw_author_name': 'D. R. Mace'},
                 {'affiliations': [{'institution_ids': ['https://openalex.org/I4210107224'],
                                    'raw_affiliation_string': 'Cavendish '
                                                              'Laboratory, '
                                                              'Madingley Road, '
                                                              'Cambridge CB3 '
                                                              'OHE, United '
                                                              'Kingdom'}],
                  'author': {'display_name': 'D. A. Ritchie',
                             'id': 'https://openalex.org/A5038426159',
                             'orcid': 'https://orcid.org/0000-0002-9844-8350'},
                  'author_position': 'last',
                  'countries': ['GB'],
                  'country_ids': ['https://openalex.org/countries/GB'],
                  'institutions': [{'country_code': 'GB',
                                    'country_id': 'https://openalex.org/countries/GB',
                                    'display_name': 'Cavendish Hospital',
                                    'id': 'https://openalex.org/I4210107224',
                                    'lineage': ['https://openalex.org/I4210107224',
                                                'https://openalex.org/I4210121323'],
                                    'ror': 'https://ror.org/01gnx5040',
                                    'type': 'healthcare',
                                    'type_id': 'https://openalex.org/institution-types/healthcare'}],
                  'is_corresponding': False,
                  'raw_affiliation_strings': ['Cavendish Laboratory, Madingley '
                                              'Road, Cambridge CB3 OHE, United '
                                              'Kingdom'],
                  'raw_author_name': 'D. A. Ritchie'}],
 'best_oa_location': {'doi': 'https://doi.org/10.48550/arXiv.cond-mat/9606004',
                      'is_accepted': False,
                      'is_oa': True,
                      'is_published': False,
                      'landing_page_url': 'https://arxiv.org/abs/cond-mat/9606004',
                      'license': None,
                      'license_id': None,
                      'pdf_url': 'https://arxiv.org/pdf/cond-mat/9606004',
                      'source': {'display_name': 'arXiv (Cornell University)',
                                 'host_organization': 'https://openalex.org/I205783295',
                                 'host_organization_lineage': ['https://openalex.org/I205783295'],
                                 'host_organization_lineage_names': ['Cornell '
                                                                     'University'],
                                 'host_organization_name': 'Cornell University',
                                 'id': 'https://openalex.org/S4306400194',
                                 'is_core': False,
                                 'is_in_doaj': False,
                                 'is_oa': True,
                                 'issn': None,
                                 'issn_l': None,
                                 'publisher': 'Cornell University',
                                 'type': 'repository',
                                 'type_id': 'https://openalex.org/source-types/repository'},
                      'version': 'submittedVersion'},
 'biblio': {'first_page': '135',
            'issue': '1',
            'last_page': '138',
            'volume': '77'},
 'citation_normalized_percentile': {'is_in_top_10_percent': True,
                                    'is_in_top_1_percent': True,
                                    'value': 0.999936},
 'cited_by_api_url': 'https://api.openalex.org/works?filter=cites:W2088963454',
 'cited_by_count': 668,
 'cited_by_percentile_year': {'max': 100, 'min': 99},
 'concepts': [{'display_name': 'Condensed matter physics',
               'id': 'https://openalex.org/C26873012',
               'level': 1,
               'score': 0.70984817,
               'wikidata': 'https://www.wikidata.org/wiki/Q214781'},
              {'display_name': 'Physics',
               'id': 'https://openalex.org/C121332964',
               'level': 0,
               'score': 0.66153264,
               'wikidata': 'https://www.wikidata.org/wiki/Q413'},
              {'display_name': 'Zeeman effect',
               'id': 'https://openalex.org/C25227350',
               'level': 3,
               'score': 0.6558186,
               'wikidata': 'https://www.wikidata.org/wiki/Q201805'},
              {'display_name': 'Fermi gas',
               'id': 'https://openalex.org/C85867844',
               'level': 3,
               'score': 0.55966187,
               'wikidata': 'https://www.wikidata.org/wiki/Q1072904'},
              {'display_name': 'Spin polarization',
               'id': 'https://openalex.org/C21690051',
               'level': 3,
               'score': 0.55094594,
               'wikidata': 'https://www.wikidata.org/wiki/Q962347'},
              {'display_name': 'Electron',
               'id': 'https://openalex.org/C147120987',
               'level': 2,
               'score': 0.54742837,
               'wikidata': 'https://www.wikidata.org/wiki/Q2225'},
              {'display_name': 'Conductance',
               'id': 'https://openalex.org/C121932024',
               'level': 2,
               'score': 0.5458215,
               'wikidata': 'https://www.wikidata.org/wiki/Q5159376'},
              {'display_name': 'Polarization (electrochemistry)',
               'id': 'https://openalex.org/C205049153',
               'level': 2,
               'score': 0.5385986,
               'wikidata': 'https://www.wikidata.org/wiki/Q2698605'},
              {'display_name': 'Spin (aerodynamics)',
               'id': 'https://openalex.org/C42704618',
               'level': 2,
               'score': 0.4714003,
               'wikidata': 'https://www.wikidata.org/wiki/Q910917'},
              {'display_name': 'Spin structure',
               'id': 'https://openalex.org/C167107555',
               'level': 3,
               'score': 0.47099704,
               'wikidata': 'https://www.wikidata.org/wiki/Q7577418'},
              {'display_name': 'Heterojunction',
               'id': 'https://openalex.org/C79794668',
               'level': 2,
               'score': 0.45940462,
               'wikidata': 'https://www.wikidata.org/wiki/Q1616270'},
              {'display_name': 'Magnetic field',
               'id': 'https://openalex.org/C115260700',
               'level': 2,
               'score': 0.42710292,
               'wikidata': 'https://www.wikidata.org/wiki/Q11408'},
              {'display_name': 'Chemistry',
               'id': 'https://openalex.org/C185592680',
               'level': 0,
               'score': 0.14159372,
               'wikidata': 'https://www.wikidata.org/wiki/Q2329'},
              {'display_name': 'Quantum mechanics',
               'id': 'https://openalex.org/C62520636',
               'level': 1,
               'score': 0.099075854,
               'wikidata': 'https://www.wikidata.org/wiki/Q944'},
              {'display_name': 'Antiferromagnetism',
               'id': 'https://openalex.org/C155355069',
               'level': 2,
               'score': 0.070628315,
               'wikidata': 'https://www.wikidata.org/wiki/Q575224'},
              {'display_name': 'Physical chemistry',
               'id': 'https://openalex.org/C147789679',
               'level': 1,
               'score': 0.0,
               'wikidata': 'https://www.wikidata.org/wiki/Q11372'},
              {'display_name': 'Thermodynamics',
               'id': 'https://openalex.org/C97355855',
               'level': 1,
               'score': 0.0,
               'wikidata': 'https://www.wikidata.org/wiki/Q11473'}],
 'concepts_count': 17,
 'corresponding_author_ids': [],
 'corresponding_institution_ids': [],
 'countries_distinct_count': 1,
 'counts_by_year': [{'cited_by_count': 7, 'year': 2024},
                    {'cited_by_count': 8, 'year': 2023},
                    {'cited_by_count': 15, 'year': 2022},
                    {'cited_by_count': 13, 'year': 2021},
                    {'cited_by_count': 12, 'year': 2020},
                    {'cited_by_count': 15, 'year': 2019},
                    {'cited_by_count': 17, 'year': 2018},
                    {'cited_by_count': 22, 'year': 2017},
                    {'cited_by_count': 24, 'year': 2016},
                    {'cited_by_count': 17, 'year': 2015},
                    {'cited_by_count': 24, 'year': 2014},
                    {'cited_by_count': 32, 'year': 2013},
                    {'cited_by_count': 26, 'year': 2012}],
 'created_date': '2016-06-24',
 'datasets': [],
 'display_name': 'Possible Spin Polarization in a One-Dimensional Electron Gas',
 'doi': 'https://doi.org/10.1103/physrevlett.77.135',
 'doi_registration_agency': 'Crossref',
 'fulltext_origin': 'pdf',
 'fwci': 10.166,
 'grants': [],
 'has_fulltext': True,
 'id': 'https://openalex.org/W2088963454',
 'ids': {'arxiv_id': 'arXiv:cond-mat/9606004',
         'doi': 'https://doi.org/10.1103/physrevlett.77.135',
         'mag': 2088963454,
         'openalex': 'https://openalex.org/W2088963454',
         'pmid': 'https://pubmed.ncbi.nlm.nih.gov/10061790'},
 'indexed_in': ['arxiv', 'crossref', 'datacite', 'pubmed'],
 'institutions_distinct_count': 1,
 'is_paratext': False,
 'is_retracted': False,
 'keywords': [{'display_name': 'Ferromagnet Structures',
               'id': 'https://openalex.org/keywords/ferromagnet-structures',
               'score': 0.512042},
              {'display_name': 'Electron Spin',
               'id': 'https://openalex.org/keywords/electron-spin',
               'score': 0.50843},
              {'display_name': 'Spin structure',
               'id': 'https://openalex.org/keywords/spin-structure',
               'score': 0.47099704}],
 'language': 'en',
 'language_id': 'https://openalex.org/languages/en',
 'locations': [{'doi': 'https://doi.org/10.1103/physrevlett.77.135',
                'is_accepted': False,
                'is_oa': False,
                'is_published': False,
                'landing_page_url': 'https://doi.org/10.1103/physrevlett.77.135',
                'license': None,
                'license_id': None,
                'pdf_url': None,
                'source': {'display_name': 'Physical Review Letters',
                           'host_organization': 'https://openalex.org/P4310320261',
                           'host_organization_lineage': ['https://openalex.org/P4310320261'],
                           'host_organization_lineage_names': ['American '
                                                               'Physical '
                                                               'Society'],
                           'host_organization_name': 'American Physical '
                                                     'Society',
                           'id': 'https://openalex.org/S24807848',
                           'is_core': True,
                           'is_in_doaj': False,
                           'is_oa': False,
                           'issn': ['0031-9007', '1079-7114', '1092-0145'],
                           'issn_l': '0031-9007',
                           'publisher': 'American Physical Society',
                           'type': 'journal',
                           'type_id': 'https://openalex.org/source-types/journal'},
                'version': None},
               {'doi': 'https://doi.org/10.48550/arXiv.cond-mat/9606004',
                'is_accepted': False,
                'is_oa': True,
                'is_published': False,
                'landing_page_url': 'https://arxiv.org/abs/cond-mat/9606004',
                'license': None,
                'license_id': None,
                'pdf_url': 'https://arxiv.org/pdf/cond-mat/9606004',
                'source': {'display_name': 'arXiv (Cornell University)',
                           'host_organization': 'https://openalex.org/I205783295',
                           'host_organization_lineage': ['https://openalex.org/I205783295'],
                           'host_organization_lineage_names': ['Cornell '
                                                               'University'],
                           'host_organization_name': 'Cornell University',
                           'id': 'https://openalex.org/S4306400194',
                           'is_core': False,
                           'is_in_doaj': False,
                           'is_oa': True,
                           'issn': None,
                           'issn_l': None,
                           'publisher': 'Cornell University',
                           'type': 'repository',
                           'type_id': 'https://openalex.org/source-types/repository'},
                'version': 'submittedVersion'},
               {'doi': None,
                'is_accepted': True,
                'is_oa': True,
                'is_published': True,
                'landing_page_url': 'http://citeseerx.ist.psu.edu/viewdoc/summary?doi=10.1.1.310.7608',
                'license': None,
                'license_id': None,
                'pdf_url': 'http://personal.rhul.ac.uk/ukap/042/PDFs/polar.pdf',
                'source': {'display_name': 'CiteSeer X (The Pennsylvania State '
                                           'University)',
                           'host_organization': 'https://openalex.org/I130769515',
                           'host_organization_lineage': ['https://openalex.org/I130769515'],
                           'host_organization_lineage_names': ['Pennsylvania '
                                                               'State '
                                                               'University'],
                           'host_organization_name': 'Pennsylvania State '
                                                     'University',
                           'id': 'https://openalex.org/S4306400349',
                           'is_core': False,
                           'is_in_doaj': False,
                           'is_oa': True,
                           'issn': None,
                           'issn_l': None,
                           'publisher': 'The Pennsylvania State University',
                           'type': 'repository',
                           'type_id': 'https://openalex.org/source-types/repository'},
                'version': 'publishedVersion'},
               {'doi': 'https://doi.org/10.1103/physrevlett.77.135',
                'is_accepted': False,
                'is_oa': False,
                'is_published': False,
                'landing_page_url': 'https://pubmed.ncbi.nlm.nih.gov/10061790',
                'license': None,
                'license_id': None,
                'pdf_url': None,
                'source': {'display_name': 'PubMed',
                           'host_organization': 'https://openalex.org/I1299303238',
                           'host_organization_lineage': ['https://openalex.org/I1299303238'],
                           'host_organization_lineage_names': ['National '
                                                               'Institutes of '
                                                               'Health'],
                           'host_organization_name': 'National Institutes of '
                                                     'Health',
                           'id': 'https://openalex.org/S4306525036',
                           'is_core': False,
                           'is_in_doaj': False,
                           'is_oa': False,
                           'issn': None,
                           'issn_l': None,
                           'publisher': None,
                           'type': 'repository',
                           'type_id': 'https://openalex.org/source-types/repository'},
                'version': None},
               {'doi': '10.48550/arxiv.cond-mat/9606004',
                'is_oa': False,
                'landing_page_url': 'https://api.datacite.org/dois/10.48550/arxiv.cond-mat/9606004',
                'license': None,
                'license_id': None,
                'pdf_url': None,
                'source': {'display_name': 'DataCite API',
                           'host_organization': 'https://openalex.org/I4210145204',
                           'host_organization_lineage': ['https://openalex.org/I4210145204'],
                           'host_organization_lineage_names': ['DataCite'],
                           'host_organization_name': 'DataCite',
                           'id': 'https://openalex.org/S4393179698',
                           'is_core': False,
                           'is_in_doaj': False,
                           'is_oa': True,
                           'issn': None,
                           'issn_l': None,
                           'publisher': None,
                           'type': 'metadata',
                           'type_id': 'https://openalex.org/source-types/metadata'},
                'version': None}],
 'locations_count': 5,
 'mesh': [],
 'open_access': {'any_repository_has_fulltext': True,
                 'is_oa': True,
                 'oa_status': 'green',
                 'oa_url': 'https://arxiv.org/pdf/cond-mat/9606004'},
 'primary_location': {'doi': 'https://doi.org/10.1103/physrevlett.77.135',
                      'is_accepted': False,
                      'is_oa': False,
                      'is_published': False,
                      'landing_page_url': 'https://doi.org/10.1103/physrevlett.77.135',
                      'license': None,
                      'license_id': None,
                      'pdf_url': None,
                      'source': {'display_name': 'Physical Review Letters',
                                 'host_organization': 'https://openalex.org/P4310320261',
                                 'host_organization_lineage': ['https://openalex.org/P4310320261'],
                                 'host_organization_lineage_names': ['American '
                                                                     'Physical '
                                                                     'Society'],
                                 'host_organization_name': 'American Physical '
                                                           'Society',
                                 'id': 'https://openalex.org/S24807848',
                                 'is_core': True,
                                 'is_in_doaj': False,
                                 'is_oa': False,
                                 'issn': ['0031-9007',
                                          '1079-7114',
                                          '1092-0145'],
                                 'issn_l': '0031-9007',
                                 'publisher': 'American Physical Society',
                                 'type': 'journal',
                                 'type_id': 'https://openalex.org/source-types/journal'},
                      'version': None},
 'primary_topic': {'display_name': 'Semiconductor Spintronics and Quantum '
                                   'Computing',
                   'domain': {'display_name': 'Physical Sciences',
                              'id': 'https://openalex.org/domains/3'},
                   'field': {'display_name': 'Physics and Astronomy',
                             'id': 'https://openalex.org/fields/31'},
                   'id': 'https://openalex.org/T10382',
                   'score': 1.0,
                   'subfield': {'display_name': 'Atomic and Molecular Physics, '
                                                'and Optics',
                                'id': 'https://openalex.org/subfields/3107'}},
 'publication_date': '1996-07-01',
 'publication_year': 1996,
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
 'related_works': ['https://openalex.org/W4388396918',
                   'https://openalex.org/W4229851530',
                   'https://openalex.org/W3106081848',
                   'https://openalex.org/W2615906336',
                   'https://openalex.org/W2077905902',
                   'https://openalex.org/W2061120179',
                   'https://openalex.org/W2059999752',
                   'https://openalex.org/W2028205391',
                   'https://openalex.org/W2014658232',
                   'https://openalex.org/W1973781145'],
 'summary_stats': {'2yr_cited_by_count': 23, 'cited_by_count': 668},
 'sustainable_development_goals': [],
 'title': 'Possible Spin Polarization in a One-Dimensional Electron Gas',
 'topics': [{'display_name': 'Semiconductor Spintronics and Quantum Computing',
             'domain': {'display_name': 'Physical Sciences',
                        'id': 'https://openalex.org/domains/3'},
             'field': {'display_name': 'Physics and Astronomy',
                       'id': 'https://openalex.org/fields/31'},
             'id': 'https://openalex.org/T10382',
             'score': 1.0,
             'subfield': {'display_name': 'Atomic and Molecular Physics, and '
                                          'Optics',
                          'id': 'https://openalex.org/subfields/3107'}},
            {'display_name': 'High-Temperature Superconductivity',
             'domain': {'display_name': 'Physical Sciences',
                        'id': 'https://openalex.org/domains/3'},
             'field': {'display_name': 'Physics and Astronomy',
                       'id': 'https://openalex.org/fields/31'},
             'id': 'https://openalex.org/T10037',
             'score': 0.9997,
             'subfield': {'display_name': 'Condensed Matter Physics',
                          'id': 'https://openalex.org/subfields/3104'}},
            {'display_name': 'Quantum Dot Devices and Semiconductors',
             'domain': {'display_name': 'Physical Sciences',
                        'id': 'https://openalex.org/domains/3'},
             'field': {'display_name': 'Physics and Astronomy',
                       'id': 'https://openalex.org/fields/31'},
             'id': 'https://openalex.org/T10022',
             'score': 0.999,
             'subfield': {'display_name': 'Atomic and Molecular Physics, and '
                                          'Optics',
                          'id': 'https://openalex.org/subfields/3107'}}],
 'topics_count': 3,
 'type': 'article',
 'type_crossref': 'journal-article',
 'type_id': 'https://openalex.org/work-types/article',
 'updated': '2024-08-13T15:33:19.837427',
 'updated_date': '2024-08-13T15:33:19.837427',
 'versions': ['https://openalex.org/W2088963454']}

"""

# PROJECT ROOT (public release). The production code resolved ROOT from the host name (cluster vs laptop);
# here it is the DATA WORKSPACE: the folder that holds data-publish/ (downloaded), data-intermediate/ (rebuilt),
# data-ground-truth/, experiment/ and visualization/. Set DISRUPT_PROJECT_ROOT to put it anywhere; the default is
# the repository root, so a plain clone + download works without configuration.
import os as _os
ROOT = Path(_os.environ.get('DISRUPT_PROJECT_ROOT') or Path(__file__).resolve().parents[1]).expanduser().resolve()
CITATION_TEXT_FOLDER = ROOT / 'data-intermediate/citation-csv'  # was ROOT/'tmp' in the first version
CITATION_NETWORK_FOLDER = ROOT / 'data-intermediate/citation-network/'
# Legacy aliases for backward compatibility
CITATION_NETWORK_MATRICES_FOLDER = CITATION_NETWORK_FOLDER
PAPER2LOCAL_FOLDER = CITATION_NETWORK_FOLDER / 'paper2local'
PAPER_META_FOLDER = CITATION_NETWORK_FOLDER / 'paper-meta'
OPENALEX_META_FOLDER = ROOT / 'data-extracted'
VISUALIZATIONS_FOLDER = ROOT / 'visualization'

# ------------------------------------------------------------
# Citation network shard configuration (100 communities)
# ------------------------------------------------------------

# current version used in 2026 Jan. Total = 123m excluding isolated papers
NUM_COMMUNITIES = 100  # partition papers by last 2 digits (0..99). Was 10 (last digit) before.
COMMUNITY_SIZES = [1233927, 1234421, 1232450, 1236574, 1234240, 1235381, 1234051, 1235669, 1234362, 1236310, 1232582, 1236342, 1233801, 1233376, 1234979, 1234256, 1234149, 1235560, 1236202, 1235344, 1235162, 1234653, 1236477, 1232725, 1234529, 1234861, 1234108, 1235030, 1230721, 1232986, 1234612, 1235227, 1234290, 1233473, 1234231, 1233409, 1233695, 1233441, 1232858, 1235856, 1234239, 1233856, 1235434, 1236072, 1230705, 1234340, 1233369, 1234148, 1235149, 1233187, 1234619, 1234815, 1235317, 1233565, 1234793, 1233233, 1233960, 1235199, 1234198, 1233481, 1233692, 1233077, 1235007, 1234834, 1233811, 1234549, 1234123, 1235311, 1234074, 1234675, 1234470, 1236269, 1234528, 1231972, 1233741, 1232656, 1234401, 1233266, 1234006, 1233956, 1236092, 1233506, 1233815, 1234910, 1234157, 1233953, 1235411, 1233307, 1233831, 1234203, 1234821, 1233527, 1235730, 1234292, 1233973, 1235871, 1232259, 1234985, 1233629, 1235450]
# previous version used in 2025 Oct. Total = 260m including isolated papers
# NUM_COMMUNITIES = 10  # partition papers by last digit (0..9).
# COMMUNITY_SIZES = [26055697, 26055825, 26052576, 26057837, 26052803, 26053728, 26049209, 26059402, 26052709, 26062437]


def paper2community(paper_id: int) -> int:
    """Map paper ID to community ID by its last digits.
    
    With NUM_COMMUNITIES=100, uses last 2 digits (paper_id % 100).
    With NUM_COMMUNITIES=10, uses last 1 digit (paper_id % 10).
    
    Args:
        paper_id: OpenAlex paper ID (numpy.int64)
    
    Returns:
        Community ID in range [0, NUM_COMMUNITIES)
    """
    return PAPERID_TYPE(paper_id) % NUM_COMMUNITIES


def citation_matrix_shard_path(
    citer_community: int,
    cited_community: int,
    matrix_format: str = 'csr',
    shard_folder: Path = CITATION_NETWORK_FOLDER,
) -> Path:
    """Get the path to a citation matrix shard file.
    
    File structure (to avoid too many files per folder):
        base_folder/citer-{citer:02d}/citation-{citer:02d}-{cited:02d}-{format}.npz
    
    Args:
        citer_community: Community ID of citing papers (0..99)
        cited_community: Community ID of cited papers (0..99)
        matrix_format: One of 'csr', 'csc', 'T-csc' (transposed CSC)
        base_folder: Root folder for citation network. Defaults to CITATION_NETWORK_FOLDER.
    
    Returns:
        Path to the .npz file
    
    Examples:
        >>> citation_matrix_shard_path(3, 15, 'csr')
        Path('.../citation-network/citer-03/citation-03-15-csr.npz')
        >>> citation_matrix_shard_path(42, 7, 'T-csc')
        Path('.../citation-network/citer-42/citation-42-07-T-csc.npz')
    """
    # Use subfolder by citer community to limit files per directory (~300 files per folder)
    return shard_folder / f'citer-{citer_community:02d}' / f'citation-{citer_community:02d}-{cited_community:02d}-{matrix_format}.npz'


def paper2local_path(community_id: int, paper2local_folder: Path = PAPER2LOCAL_FOLDER) -> Path:
    """Get the path to a paper2local mapping pickle file.
    
    File structure:
        base_folder/paper2local/paper2local-{community:02d}.pickle
    
    Args:
        community_id: Community ID (0..99)
        base_folder: Root folder for citation network. Defaults to CITATION_NETWORK_FOLDER.
    
    Returns:
        Path to the .pickle file
    
    Examples:
        >>> paper2local_path(5)
        Path('.../citation-network/paper2local/paper2local-05.pickle')
    """
    return paper2local_folder / f'paper2local-{community_id:02d}.pickle'


def ensure_citation_network_folders(shard_folder: Path = CITATION_NETWORK_FOLDER, paper2local_folder: Path = PAPER2LOCAL_FOLDER):
    """Create all necessary subfolders for citation network storage.
    
    Creates:
        base_folder/paper2local/
        base_folder/citer-00/ through base_folder/citer-99/
    """
    # Create paper2local folder
    paper2local_folder.mkdir(parents=True, exist_ok=True)
    # Create citer-XX subfolders
    for citer_id in range(NUM_COMMUNITIES):
        (shard_folder / f'citer-{citer_id:02d}').mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------
# Citation network shard configuration (100 communities)
# ------------------------------------------------------------

# ------------------------------------------------------------
# Team size and reference length binning configuration. Drop reflen = 0 entirely
# ------------------------------------------------------------

class TEAMSIZE:
    """Team size binning scheme.
    1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11-12, 13-15, 16-20, 21-30, 31+
    Individual bins 1-10, then merged bins up to CUTOFF-1, then a single tail bin at CUTOFF+.
    Determined after step 1 of 2026-01-25-analyze-teamsize-reflen-distribution.py.
    Excluded: team_size = 0 (anomalous data).
    """

    CUTOFF = 31

    # Build bin definitions: list of (low, high, label)
    BIN_DEFS = [
        (1, 1, '1'),
        (2, 2, '2'),
        (3, 3, '3'),
        (4, 4, '4'),
        (5, 5, '5'),
        (6, 6, '6'),
        (7, 7, '7'),
        (8, 8, '8'),
        (9, 9, '9'),
        (10, 10, '10'),
        (11, 12, '11-12'),
        (13, 15, '13-15'),
        (16, 20, '16-20'),
        (21, 30, '21-30'),
        (31, 9999, '31+'),  # 9999 as upper bound for "31+"
    ]

    LABELS = [t[2] for t in BIN_DEFS]  # ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11-12', '13-15', '16-20', '21-30', '31+']
    TAIL_GROUP = f'{CUTOFF}+'   # '31+'

    # Pre-computed lookup: label → representative numeric value (int)
    # Fine bins (low == high): exact value; coarse bins: arithmetic midpoint (rounded);
    # tail bin: lower bound (upper bound is artificial 9999).
    _bin2val = {}
    for _low, _high, _label in BIN_DEFS:
        if _label.endswith('+'):                       # tail bin
            _bin2val[_label] = _low
        elif _low == _high:                            # fine bin
            _bin2val[_label] = _low
        else:                                          # coarse bin (linear, not log-spaced)
            _bin2val[_label] = round((_low + _high) / 2)

    # Representative numeric x-values for all bins (same order
    NUMERIC = []
    for _label in LABELS:
        NUMERIC.append(_bin2val[_label])

    # Viridis color mapping: label → RGBA tuple
    COLORS = {}
    for _i, _label in enumerate(LABELS):
        COLORS[_label] = plt.cm.viridis(_i / max(len(LABELS) - 1, 1))

    @staticmethod
    def teamsize2bin(teamsize: int) -> str:
        """Map team size to bin label."""
        for low, high, label in TEAMSIZE.BIN_DEFS:
            if low <= teamsize <= high:
                return label
        raise ValueError(f"Invalid team size: {teamsize}")

    @staticmethod
    def bin2teamsize(teamsize_bin: str) -> int:
        """Convert a team size bin label to a representative integer value.

        Fine bins (low == high): exact value.
        Coarse bins: arithmetic midpoint of [low, high], rounded.
        Tail bin: lower bound of the tail range.
        """
        try:
            return TEAMSIZE._bin2val[teamsize_bin]
        except KeyError:
            raise ValueError(f"Unknown team size bin: {teamsize_bin}")

class ALGORITHMIC_REFLEN:
    """Algorithmic ref-len binning scheme.
    1, 2, 3, ..., 47, 48, 49, 50+
    Individual bins 1 to CUTOFF-1, then a single tail bin at CUTOFF+.
    Designed for algo4.  DROP bin "0".
    Determined after step 2 of 2026-01-25-analyze-teamsize-reflen-distribution.py.
    """

    CUTOFF = 50

    # Build bin definitions: list of (low, high, label)
    # ref len bins: 1, 2, 3, ..., 49, 50+. The last bin is merged from 50 (inclusive) to infinity.
    BIN_DEFS = []
    for _i in range(1, CUTOFF):
        BIN_DEFS.append((_i, _i, str(_i)))
    BIN_DEFS.append((CUTOFF, 10**6, f'{CUTOFF}+'))

    LABELS = [t[2] for t in BIN_DEFS]  # ['1', '2', '3', ... '47' , '48', '49', '50+']
    TAIL_BIN = f'{CUTOFF}+'  # '50+'

    # Bin edges for pd.cut(right=False): [1, 2, ..., CUTOFF, 10^6]
    BINS = list(range(1, CUTOFF + 1)) + [10**6]

    # Pre-computed lookup: label → representative numeric value (int)
    # All bins are either fine (low == high) or tail; both use lower bound.
    _bin2val = {_label: _low for _low, _high, _label in BIN_DEFS}

    # Representative numeric x-values for all bins (same order as LABELS).
    NUMERIC = [_low for _low, _high, _label in BIN_DEFS]

    @staticmethod
    def reflen2bin(reflen: int) -> str:
        """Map reflen to algorithmic bin label.

        ref len bins: 1, 2, ..., 49, 50+.  The last bin is merged from 50 (inclusive) to infinity.
        """
        reflen = int(reflen)
        if reflen < 1:
            raise ValueError(f"Invalid reflen: {reflen}")
        return str(reflen) if reflen < ALGORITHMIC_REFLEN.CUTOFF else ALGORITHMIC_REFLEN.TAIL_BIN

    @staticmethod
    def bin2reflen(reflen_bin: str) -> int:
        """Convert an algorithmic reflen bin label to a representative integer value.

        Fine bins: exact value.
        Tail bin: lower bound of the tail range.
        """
        try:
            return ALGORITHMIC_REFLEN._bin2val[reflen_bin]
        except KeyError:
            raise ValueError(f"Unknown algorithmic reflen bin: {reflen_bin}")


class OBSERVATIONAL_REFLEN:
    """Observational ref-len binning scheme.
    1, 2, ..., 47, 48, 49, 50, 51-63, 64-80, 81-100, 101-126, 127-159, 160-200, 201-251, 252-316, 317-397, 398-499, 500+
    Fine individual bins up to FINE_LIMIT, then log-spaced coarse bins up to
    CUTOFF, then a single tail bin.
    """

    FINE_LIMIT = 50    # individual bins: 1, 2, ..., 50
    CUTOFF = 500       # tail merged at this value
    N_LOG_BINS = 10    # number of log-spaced bins in coarse region

    # Generate log-spaced bin edges for the coarse region
    _edges = np.unique(np.round(np.geomspace(
        FINE_LIMIT + 1, CUTOFF, N_LOG_BINS + 1
    )).astype(int))
    _edges[0] = FINE_LIMIT + 1   # ensure exact start
    _edges[-1] = CUTOFF           # ensure exact end

    # Build bin definitions: list of (low, high, label)
    BIN_DEFS = []
    for _i in range(1, FINE_LIMIT + 1):                                      # fine bins
        BIN_DEFS.append((_i, _i, str(_i)))
    for _j in range(len(_edges) - 1):                                        # coarse log bins
        _low, _high = int(_edges[_j]), int(_edges[_j + 1]) - 1
        BIN_DEFS.append((_low, _high, f'{_low}-{_high}' if _low != _high else str(_low)))
    BIN_DEFS.append((int(_edges[-1]), 10**7, f'{int(_edges[-1])}+'))         # tail

    LABELS = [t[2] for t in BIN_DEFS]

    # Pre-computed lookup: label → representative numeric value (int)
    # Fine bins (low == high): exact value; coarse bins: geometric midpoint (rounded);
    # tail bin: lower bound (upper bound is artificial 10^7).
    _bin2val = {}
    for _low, _high, _label in BIN_DEFS:
        if _label.endswith('+'):                       # tail bin
            _bin2val[_label] = _low
        elif _low == _high:                            # fine bin
            _bin2val[_label] = _low
        else:                                          # coarse log bin
            _bin2val[_label] = round(float(np.sqrt(_low * _high)))

    # Representative numeric x-values for all bins (same order as LABELS).
    NUMERIC = []
    for _label in LABELS:
        NUMERIC.append(_bin2val[_label])

    @staticmethod
    def reflen2bin(reflen: int) -> str:
        """Map reflen to observational bin label. Fine bins for 1..FINE_LIMIT, log bins above."""
        reflen = int(reflen)
        if reflen < 1:
            raise ValueError(f"Invalid reflen: {reflen}")
        if reflen <= OBSERVATIONAL_REFLEN.FINE_LIMIT:
            return str(reflen)
        if reflen >= int(OBSERVATIONAL_REFLEN._edges[-1]):
            return OBSERVATIONAL_REFLEN.BIN_DEFS[-1][2]  # tail label
        idx = np.searchsorted(OBSERVATIONAL_REFLEN._edges, reflen, side='right') - 1
        return OBSERVATIONAL_REFLEN.BIN_DEFS[OBSERVATIONAL_REFLEN.FINE_LIMIT + idx][2]

    @staticmethod
    def bin2reflen(reflen_bin: str) -> int:
        """Convert an observational reflen bin label to a representative integer value.

        Fine bins (1..FINE_LIMIT): exact value.
        Coarse log bins: geometric midpoint of [low, high], rounded.
        Tail bin: lower bound of the tail range.
        """
        try:
            return OBSERVATIONAL_REFLEN._bin2val[reflen_bin]
        except KeyError:
            raise ValueError(f"Unknown observational reflen bin: {reflen_bin}")

# ------------------------------------------------------------
# Team size and reference length binning configuration
# ------------------------------------------------------------






# logger

# load 2019 Nature data and 2024 OpenAlex data in chunks
@deprecated("load_chunks() uses legacy 3-column CSV format (mag_id, authors_count, reference_list_length). "
            "Use parquet files from 2026-02-11-extract-paper-meta.py instead.")
def load_chunks(logger=None, 
                nature_data_file="../data-lingfei/Aggregated_20210521.txt", 
                nature_data_chunk_size=1000000,
                openalex_data_files="../data-extracted/*.csv"):
    """ columns: MAGpaperID,year,field,teamsize,citation,disruption.    """
    # prepare logger
    if logger is None:
        logger = prepare_logger('load_chunks()')
    # prepare 2019 Nature data
    nature_data_num_lines = get_lines(nature_data_file)  # int, nature_data_num_lines = 19,495,814
    nature_data_num_chunks = int(nature_data_num_lines / nature_data_chunk_size) + 1
    nature_data_chunk_iterator = pd.read_csv(nature_data_file, sep="\t", header=None, index_col=0,
                       names=["paper ID", "year", "field", "teamsize", "citation", "disruption"],
                       dtype={"paper ID": np.int64, "year": int, "field": int, "teamsize": int, "citation": int, "disruption": float},
                       chunksize=nature_data_chunk_size)
    # prepare OpenAlex data
    openalex_data_num_files = len(list(glob.glob(openalex_data_files)))  # int, openalex_data_num_files = 216
    read_openalex = lambda csv_file: pd.read_csv(csv_file, index_col=0,
                                                 dtype={"mag_id": np.int64, "authors_count": int, "reference_list_length": int})
    # start scanning
    start_time = datetime.datetime.now()
    for i, nature_data_chunk in enumerate(nature_data_chunk_iterator):
        """ nature_data_chunk =
                        year  field  teamsize  citation  disruption
            paper ID
            2588744724  2017      7         7        13    0.000472
            2588745037  2017      7         6         7   -0.000430
            2588745453  2017      7         5         5   -0.001571
            2588747389  2017      7         2         2   -0.000220
            2588747760  2017      7         5         9   -0.004537
            ...          ...    ...       ...       ...         ...
            2803238785  2018      7         7         4   -0.000036
            2803239341  2018      7         4         2   -0.000217
            2803239390  2018      7         7         7   -0.004259
            2803239536  2018      7         5         9   -0.000544
            2803239565  2018      7         2         1   -0.000686
            [1000000 rows x 5 columns]
        """
        for j, csv_file in enumerate(glob.glob(openalex_data_files)):
            # report progress
            current_progress = i * openalex_data_num_files + j
            if 0 == current_progress % 100:
                logger.info(f'Nature data chunk {i}, OpenAlex data file {csv_file}.')
                estimate_finish_time(logger, start_time, current_progress=current_progress, target=nature_data_num_chunks * openalex_data_num_files)
            # load openalex data
            openalex_data = read_openalex(csv_file)
            """ openalex_data =
                            authors_count  reference_list_length
                mag_id
                2063111780              6                     11
                2063127783              4                     31
                2063146063              4                     26
                2063200971              2                     62
                2063213614              8                      0
                ...                   ...                    ...
                1568408396              1                      0
                1568408444              1                      0
                1568409542              1                      0
                1568410333              1                      0
                1568411010              4                      0
                [13873570 rows x 2 columns]
            """
            # align to output
            # since both tables have "paper ID" and "mag_id" as indices, directly concat them to merge
            aligned_data = pd.concat([nature_data_chunk, openalex_data], join='inner', axis=1) 
            """ aligned_data =
                            year  field  teamsize  citation  disruption  authors_count  reference_list_length
                1976474711  1960      6         1       530    0.095207              1                      6
            """
            if 0 < len(aligned_data):
                yield aligned_data
            else:
                continue
# load_chunks()


# 2024-10 incomplete: convert multiple csv files to a HDF5 data file.
def convert_csv_to_hdf5(csv_files, hdf5_filename, logger=None, file2group=lambda file:Path(file).stem.split('-')[0]):
    """ Convert grouped CSV files into a single HDF5 file. Each csv file will be an HDF5 group. Each row in csv file will be a dataset.
    :param csv_folder: Folder containing the CSV files.
    :param hdf5_filename: The name of the output HDF5 file.
    :param file2group: convert csv file name to group name. default: take the first part before '-' in the file name.
    :example:
        convert_csv_to_hdf5(csv_files=Path(csv_folder).glob('*-citing.csv'), 
                            hdf5_filename=ROOT/'data-intermediate/citing.hdf5', 
                            logger=prepare_logger(),
                            file2group=lambda file:Path(file).stem.split('-')[0])
    """
    num_csv_files = len(csv_files)  # theoretically, this should be 1000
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

# 2025-10-17 growing_list()
import numpy as np
class growing_list:
    """
    A growable list with manual preallocation and efficient appending.
    - More memory-efficient than list. More flexible in sizing than array.array. More efficient in appending and extending than numpy.array.
    - Behaves like a normal Python list (inherits all list methods)
    - Keeps track of current logical length via pivot
    - Doubles capacity when full
    - Provides tolist() and to_numpy() for conversion

    Example:
            
        >>> buf = growing_list(capacity=10, type_code="I")
        >>> print(f"{len(buf)=}, {buf.tolist()=}")
        len(buf)=0, buf.tolist()=[]
        >>> for i in range(25):
        ...     buf.append(i)
        >>> print(f"{len(buf)=}, {buf=}")
        len(buf)=25, buf=[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24]
        >>> print(buf.tolist()[:10])
        [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
        >>> print(buf[5])
        5
        >>> print(buf[2:9])
        array('I', [2, 3, 4, 5, 6, 7, 8])
        >>> arr = buf.tonumpy()
        >>> print(arr[2:10], arr.dtype)
        [2 3 4 5 6 7 8 9] uint32
        >>> buf.extend([100, 101, 102])
        >>> print(f"{len(buf)=}, {buf=}")
        len(buf)=28, buf=[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 100, 101, 102]
        >>> buf[10] = 10
        Traceback (most recent call last):
        NotImplementedError: growing_list does not support direct item or slice assignment.
    """
    __slots__ = ('data', 'capacity', 'pivot', 'type_code')

    def __init__(self, capacity: int = 1_000, type_code: str = "I"):
        """ Args:
            capacity: initial capacity (number of pre-filled zeros)
            type_code: type hint for conversion to numpy ('I' = uint32, 'i' = int32)
                       check https://docs.python.org/3.14/library/array.html for type code.
        """
        from array import array
        # preallocate with zeros
        self.capacity = capacity
        self.data = array(type_code, [0]) * self.capacity
        self.pivot = 0  # next available slot
        self.type_code = type_code

    def __len__(self):
        """Number of valid elements stored (not counting unused preallocated slots)."""
        return self.pivot

    def __getitem__(self, idx):
        """Allow indexing and slicing like a list."""
        if isinstance(idx, slice):
            return self.data[:self.pivot][idx.start:idx.stop:idx.step].tolist()
        return self.data[:self.pivot][idx]

    def __setitem__(self, idx, value):
        raise NotImplementedError("growing_list does not support direct item or slice assignment.")

    def append(self, value):
        """Append one value, doubling capacity if full."""
        if self.pivot == self.capacity:
            # double capacity
            self.data.extend([0] * self.capacity)
            self.capacity *= 2
        self.data[self.pivot] = value
        self.pivot += 1

    def extend(self, iterable):
        """Append multiple values efficiently."""
        from array import array
        # when needed, grow capacity to fit
        while self.capacity < self.pivot + len(iterable):
            self.data.extend([0] * self.capacity)
            self.capacity *= 2
        self.data[self.pivot:self.pivot + len(iterable)] = array(self.type_code, iterable)
        self.pivot += len(iterable)

    def __repr__(self):
        return repr(self.tolist())

    def tolist(self):
        """Return only the valid portion as a normal Python list."""
        return self.data[:self.pivot].tolist()

    def tonumpy(self):
        """ Convert to a NumPy array (zero-copy).
        dtype defaults to uint32/int32 according to type_code.
        """
        return np.frombuffer(self.data[:self.pivot], dtype=self.type_code)

    def nbytes(self):
        """Return total bytes allocated for numeric buffer."""
        _, length = self.data.buffer_info()
        return length * self.data.itemsize
# growing_list()


# 2025-10-21 memory consumption estimation
# --- by ChatGPT ---
import os, sys
try:
    import psutil
except Exception:
    psutil = None

def get_mem_mb(mode: str = "uss") -> float:
    """
    mode: 'uss' (best), 'pss', 'rss'
    - uss: unique set size (private resident) – requires psutil or smaps
    - pss: proportional set size – from /proc/self/smaps_rollup
    - rss: resident set size – always available, but includes shared pages
    """
    # Prefer psutil
    if psutil is not None:
        p = psutil.Process(os.getpid())
        if mode == "uss":
            return p.memory_full_info().uss / (1024**2)
        elif mode == "pss":
            # Not always available via psutil; use smaps fallback below
            pass
        else:  # rss
            return p.memory_info().rss / (1024**2)

    # Fallback to /proc/self/smaps_rollup (Linux) for PSS/USS
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/self/smaps_rollup") as f:
                vals = {}
                for line in f:
                    if ":" in line:
                        k, v = line.split(":", 1)
                        k = k.strip()
                        if k in ("Pss", "Private_Clean", "Private_Dirty"):
                            vals[k] = int(v.strip().split()[0])  # kB
                if mode == "uss":
                    # Approximate USS = Private_Clean + Private_Dirty
                    priv_kb = vals.get("Private_Clean", 0) + vals.get("Private_Dirty", 0)
                    return priv_kb / 1024.0
                elif mode == "pss":
                    return vals.get("Pss", 0) / 1024.0
        except Exception:
            pass

    # Last-resort: /proc/self/status VmRSS (RSS; includes shared)
    try:
        if sys.platform.startswith("linux"):
            with open("/proc/self/status") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        kb = int(line.split()[1])
                        return kb / 1024.0
    except Exception:
        pass

    # Give up
    return float("nan")

def sparse_nbytes(M) -> int:
    """Bytes held by a SciPy sparse matrix (data + indices + indptr)."""
    if M is None:
        return 0
    return (getattr(M, "data", 0).nbytes +
            getattr(M, "indices", 0).nbytes +
            getattr(M, "indptr", 0).nbytes)

def log_mem(logger, note: str, *objs):
    """Log USS (preferred) and object sizes."""
    uss = get_mem_mb("uss")
    rss = get_mem_mb("rss")
    extra = sum(sparse_nbytes(o) for o in objs if o is not None) / (1024**2)
    if logger is None:
        print(f"[mem] {note} | USS={uss:,.1f} MB, RSS={rss:,.1f} MB, objs~={extra:,.1f} MB")
    else:
        logger.info(f"[mem] {note} | USS={uss:,.1f} MB, RSS={rss:,.1f} MB, objs~={extra:,.1f} MB")

# 2025-10-21 memory consumption estimation
# --- by ChatGPT ---




# Example usage
if __name__ == "__main__":
    buf = buffer_list(capacity=10, type_code="I")
    for i in range(25):
        buf.append(i)
    print(f"len={len(buf)}, cap={buf.cap}")
    print(buf.tolist()[:10])
    arr = buf.tonumpy()
    print(arr[:10], arr.dtype)