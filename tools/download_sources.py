#!/usr/bin/env python3
"""Download and SHA-256-verify every source into data/sources/.

Every file is pinned: a byte or hash mismatch is a hard error (the upstream
publication changed and the build must be re-reviewed, not silently rebuilt).
Plain HTTP(S) GETs only. The pinned fec database is not downloaded; the build
ATTACHes it read-only at its immutable revision URL.
"""

from __future__ import annotations

import hashlib
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(HERE, '..', 'data', 'sources')

# relative path -> (url, bytes, sha256)
MANIFEST = {
    'fec_results/federalelections2016.xlsx': (
        'https://www.fec.gov/documents/1890/federalelections2016.xlsx',
        1549194, 'b4a1d1383602bc388cfbdf1fbea2476476d32e0b44b44236d3a3910fa9782eb6'),
    'fec_results/federalelections2018.xlsx': (
        'https://www.fec.gov/documents/2706/federalelections2018.xlsx',
        602712, 'f2c42311862b4927df2ca5908c5f9c8f8da6221a8db88fd00434a22ec1e0e303'),
    'fec_results/federalelections2020.xlsx': (
        'https://www.fec.gov/documents/4228/federalelections2020.xlsx',
        6251110, '5073b6d2c76c86c941508dfb1a11cc497e8529b0068c5132aceb0f385c19352e'),
    'fec_results/federalelections2022.xlsx': (
        'https://www.fec.gov/documents/5676/federalelections2022.xlsx',
        3179722, 'cdb258ea23803e50d752bcea19faa39b3c201eb960094bcb556c3a38c2350897'),
    'fec_results/2024presgeresults.xlsx': (
        'https://www.fec.gov/documents/5645/2024presgeresults.xlsx',
        21376, '68acdee2924d771b92a05cd950dec850b462c633c05563207ac7e206116e7366'),
    'clerk/statistics2024.pdf': (
        'https://clerk.house.gov/member_info/electionInfo/2024/statistics2024.pdf',
        608100, 'd4ba800fc17135b616ae556c92861080ab962d95916ace34b546c5aac824aec4'),
    'context/2024congressgecands.xlsx': (
        'https://www.fec.gov/documents/5548/2024congressgecands.xlsx',
        1793414, 'b142427552dd9f5b7ce1a72393d9ad5ac3d58773c9c53202759e04c8835103b3'),
    'weball/weball16.zip': ('https://www.fec.gov/files/bulk-downloads/2016/weball16.zip',
                            132262, '9362f7a14194e6bffbfd24e7207de7dd7613ded77c6ccb822ac6a730bd4208f6'),
    'weball/weball18.zip': ('https://www.fec.gov/files/bulk-downloads/2018/weball18.zip',
                            171196, '8300737cc76343a414c80f933c3ab7f462925749528ba4fc1cd79c57f8e655a9'),
    'weball/weball20.zip': ('https://www.fec.gov/files/bulk-downloads/2020/weball20.zip',
                            183085, '9ae3dd378e99f2b8026e47db43816fc7ce1596c6352f6314e63393e4927c5624'),
    'weball/weball22.zip': ('https://www.fec.gov/files/bulk-downloads/2022/weball22.zip',
                            190725, '4f8966e8ce4ba563d57acfc40e2ca0e3eaa668787f01783a442553e5ff3f17ec'),
    'weball/weball24.zip': ('https://www.fec.gov/files/bulk-downloads/2024/weball24.zip',
                            174295, '2bb156379b928c3749114b1a33c37efdddc4729072824196ceff3102ba093ec0'),
    'weball/webl16.zip': ('https://www.fec.gov/files/bulk-downloads/2016/webl16.zip',
                          96226, 'f40a78fbb04cfe43eef5dbf0367a908a8e8636d5ecda2d591ede3d256cb1c2b4'),
    'weball/webl18.zip': ('https://www.fec.gov/files/bulk-downloads/2018/webl18.zip',
                          135031, '43fd4a938fa777fe71ec435d253193c716154516cd7707de8bed69f4b4861d8e'),
    'weball/webl20.zip': ('https://www.fec.gov/files/bulk-downloads/2020/webl20.zip',
                          134560, '89c51fd61e1d44874859a1ab05561c49b3e5a35d633c096d28fb8cae454f65e8'),
    'weball/webl22.zip': ('https://www.fec.gov/files/bulk-downloads/2022/webl22.zip',
                          143822, '5f43682605044f964698cf6cbaba104c3cb6251913809557484966ad00841db7'),
    'weball/webl24.zip': ('https://www.fec.gov/files/bulk-downloads/2024/webl24.zip',
                          121855, '8300cea4eaf0510d6824dff5c37b1ad4e842fce4d7c6f95bddc753cf6cb8764c'),
    'weball/candidate_summary_2016.csv': (
        'https://www.fec.gov/files/bulk-downloads/2016/candidate_summary_2016.csv',
        1657972, '62e6e26926e0e52b02f2c7ee003f7e7cf70d0e3c7c4c9cbe1c458b7c23e4bdfd'),
    'weball/candidate_summary_2018.csv': (
        'https://www.fec.gov/files/bulk-downloads/2018/candidate_summary_2018.csv',
        1470129, 'aa966f509ca1910435a5ec36716cc110ce49c5fd8ea105fbc5ca741683028ee1'),
    'weball/candidate_summary_2020.csv': (
        'https://www.fec.gov/files/bulk-downloads/2020/candidate_summary_2020.csv',
        1908979, 'a112d5318fcbd3d9ecbd55d57990f97910cbbb7c400b046fc6252715f9768f67'),
    'weball/candidate_summary_2022.csv': (
        'https://www.fec.gov/files/bulk-downloads/2022/candidate_summary_2022.csv',
        1730714, 'b0d117e087e82fe1aa6711ca112e5ae91a2b0445a6a7110807413940e105635a'),
    'weball/candidate_summary_2024.csv': (
        'https://www.fec.gov/files/bulk-downloads/2024/candidate_summary_2024.csv',
        1950988, 'd0fc24a9ec17cbded781495a8a51503a33b8106c6f1c113a22cb2aac3de5d55e'),
    'dicts/weball.txt': ('https://www.fec.gov/files/bulk-downloads/data_dictionaries/weball.txt',
                         11645, '1ec124d762ca3e7c14ab056b2929ef63af6aebbc757c62e531b90b55f01c15b5'),
    'dicts/webl.txt': ('https://www.fec.gov/files/bulk-downloads/data_dictionaries/webl.txt',
                       11645, '1ec124d762ca3e7c14ab056b2929ef63af6aebbc757c62e531b90b55f01c15b5'),
    'dicts/all_candidates_description.html': (
        'https://www.fec.gov/campaign-finance-data/all-candidates-file-description/',
        32602, 'e058980ff3c345c53741e25b4e104a760b25860e5bb2e80711495d04de168a22'),
    'dicts/candidate_summary_description.html': (
        'https://www.fec.gov/campaign-finance-data/candidate-summary-file-description/',
        39885, '47d0521fe68400e64090fb2cd0248c230b782926eeb46d18429c991c729c115b'),
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    bad = 0
    for rel, (url, size, digest) in MANIFEST.items():
        dest = os.path.join(DEST, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if not os.path.exists(dest):
            print(f'GET {url}')
            req = urllib.request.Request(url, headers={'User-Agent': 'datapond-build/0.1'})
            with urllib.request.urlopen(req) as r, open(dest, 'wb') as f:
                f.write(r.read())
        got_size, got_sha = os.path.getsize(dest), sha256(dest)
        if (got_size, got_sha) != (size, digest):
            print(f'MISMATCH {rel}: {got_size}/{got_sha} != {size}/{digest}')
            bad += 1
        else:
            print(f'ok {rel}')
    if bad:
        sys.exit(f'{bad} source file(s) differ from the pinned identities')


if __name__ == '__main__':
    main()
