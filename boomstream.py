#!/usr/bin/env python3

import os
import re
import sys
import json
import time
import shutil
import subprocess
import argparse
from base64 import b64decode
from lxml.html import fromstring

import requests

XOR_KEY = 'bla_bla_bla'

headers = {
  'authority': 'play.boomstream.com',
  'pragma': 'no-cache',
  'cache-control': 'no-cache',
  'upgrade-insecure-requests': '1',
  'user-agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/81.0.4044.92 Safari/537.36',
  'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.9',
  'sec-fetch-site': 'none',
  'sec-fetch-mode': 'navigate',
  'sec-fetch-user': '?1',
  'sec-fetch-dest': 'document',
  'accept-language': 'en-US,en;q=0.9,ru;q=0.8,es;q=0.7,de;q=0.6'}

class App():

    def __init__(self):
        parser = argparse.ArgumentParser(description='boomstream.com downloader')
        parser.add_argument('--url', type=str, required=True)
        parser.add_argument('--pin', type=str, required=False)
        parser.add_argument('--use-cache', action='store_true', required=False)
        parser.add_argument('--resolution', type=str, required=False)
        parser.add_argument('--cookie', type=str, required=False,
                            help='Raw Cookie header value from browser session')
        parser.add_argument('--cookies-file', type=str, required=False,
                            help='Path to cookies.txt in Netscape format')
        parser.add_argument('--referer', type=str, required=False,
                            help='Optional Referer header for protected streams')
        parser.add_argument('--http-retries', type=int, required=False, default=8,
                            help='Retry count for transient HTTP errors (5xx/429)')
        parser.add_argument('--http-timeout', type=int, required=False, default=30,
                            help='HTTP timeout in seconds')
        parser.add_argument('--runtime-dir', type=str, required=False, default='.boomstream-runs',
                            help='Directory for temporary runtime artifacts')
        parser.add_argument('--keep-artifacts', action='store_true', required=False,
                            help='Keep runtime artifacts after successful run')
        parser.add_argument('--output-dir', type=str, required=False, default='.',
                            help='Directory for final MP4 output')
        self.args = parser.parse_args()
        self.run_id = time.strftime("%Y%m%d-%H%M%S")
        self.run_dir = os.path.join(self.args.runtime_dir, self.run_id)
        self.chunks_dir = os.path.join(self.run_dir, 'chunks')
        os.makedirs(self.chunks_dir, exist_ok=True)
        self.output_dir = os.path.abspath(self.args.output_dir)
        os.makedirs(self.output_dir, exist_ok=True)
        self.path_html = os.path.join(self.run_dir, 'result.html')
        self.path_config = os.path.join(self.run_dir, 'boomstream.config.json')
        self.path_playlist = os.path.join(self.run_dir, 'boomstream.playlist.m3u8')
        self.path_chunklist = os.path.join(self.run_dir, 'boomstream.chunklist.m3u8')
        self.path_joined_ts = os.path.join(self.run_dir, 'video.ts')
        self.http = requests.Session()
        self.http.headers.update(headers)
        if self.args.referer:
            self.http.headers['referer'] = self.args.referer
        self.load_auth()

    def load_auth(self):
        if self.args.cookie:
            self.http.headers['cookie'] = self.args.cookie
        if self.args.cookies_file:
            if not os.path.exists(self.args.cookies_file):
                raise Exception("Cookies file does not exist: %s" % self.args.cookies_file)
            with open(self.args.cookies_file, 'rt') as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    if line.startswith('#HttpOnly_'):
                        line = line[len('#HttpOnly_'):]
                    elif line.startswith('#'):
                        continue
                    parts = line.split('\t')
                    if len(parts) < 7:
                        continue
                    domain, _, path, secure, expires, name, value = parts[:7]
                    self.http.cookies.set(
                        name=name,
                        value=value,
                        domain=domain,
                        path=path,
                        secure=(secure.upper() == 'TRUE')
                    )

    def http_get(self, url):
        retries = max(1, int(self.args.http_retries))
        timeout = max(1, int(self.args.http_timeout))
        last_error = None
        for attempt in range(1, retries + 1):
            try:
                r = self.http.get(url, timeout=timeout)
                if r.status_code < 400:
                    return r
                # Retry only transient errors
                if r.status_code not in (429, 500, 502, 503, 504):
                    raise Exception("HTTP error %s for URL: %s" % (r.status_code, url))
                last_error = "HTTP error %s for URL: %s" % (r.status_code, url)
            except requests.RequestException as e:
                last_error = str(e)
            if attempt < retries:
                time.sleep(min(10, attempt))
        raise Exception(last_error if last_error else "HTTP error for URL: %s" % url)

    def get_token(self):
        if 'records' in self.config['mediaData'] and len(self.config['mediaData']['records']) > 0:
            return b64decode(self.config['mediaData']['records'][0]['token']).decode('utf-8')
        else:
            return b64decode(self.config['mediaData']['token']).decode('utf-8')

    def get_m3u8_url(self):
        if 'records' in self.config['mediaData'] and len(self.config['mediaData']['records']) > 0:
            return b64decode(self.config['mediaData']['records'][0]['links']['hls']).decode('utf-8')
        else:
            return b64decode(self.config['mediaData']['links']['hls']).decode('utf-8')

    def get_boomstream_config(self, page):
        """
        Evals value assigned to window.boomstreamConfig variable as JSON. This is ugly,
        but still better than using regular expressions to extract all needed variables
        from HTML page.
        """
        html = fromstring(page)
        result = None

        for script in html.xpath('//script'):
            script_content = script.text_content()
            m = re.search(r'window\.boomstreamConfig\s*=\s*({.*?});', script_content, flags=re.M | re.S)
            if m is not None:
                result = json.loads(m.group(1))

        if result is None:
            raise Exception("Could not get boomstreamConfig from the main page")

        with open(self.path_config, 'wt') as f:
            if "translations" in result:
                del result["translations"]
            f.write(json.dumps(result, ensure_ascii=False, indent=4))

        return result

    def get_playlist(self, url):
        if self.args.use_cache and os.path.exists(self.path_playlist):
            return open(self.path_playlist).read()

        r = self.http_get(url)

        with open(self.path_playlist, 'wt') as f:
            f.write(r.text)

        return r.text

    def res2int(self, resolution):
        if 'x' in resolution:
            return int(resolution.split('x')[0]) * int(resolution.split('x')[1])
        else:
            return int(resolution)

    def extract_chunklist_urls(self, playlist):
        result = []
        resolution = None

        for line in playlist.split('\n'):
            if line.startswith('#EXT-X-STREAM-INF'):
                m = re.search(r'RESOLUTION=(\d+x\d+)', line)
                if m is not None:
                    resolution = m.group(1)
                else:
                    m = re.search(r'BANDWIDTH=(\d+)', line)
                    if m is not None:
                        resolution = m.group(1)
                    else:
                        raise Exception("Could not get resolution from EXT-X-STREAM-INF")
            elif resolution is not None:
                result.append([resolution, line, self.res2int(resolution)])
                resolution = None

        return result

    def get_chunklist(self, playlist):
        all_chunklists = self.extract_chunklist_urls(playlist)
        print("This video is available in the following resolutions: %s" % \
                ", ".join(i[0] for i in all_chunklists))

        if self.args.resolution is not None:
            url = None
            for item in all_chunklists:
                if item[0] == self.args.resolution:
                    url = item[1]
                    break
            if url is None:
                raise Exception("Playlist for resolution specifeid is --resolution " \
                                "argument is not found")
        else:
            # If the resolution is not specified in args, pick the best one
            url = sorted(all_chunklists, key=lambda x: x[2])[-1][1]

        print("URL: %s" % url)

        if url is None:
            raise Exception("Could not find chunklist in playlist data")

        if self.args.use_cache and os.path.exists(self.path_chunklist):
            return open(self.path_chunklist).read()

        r = self.http_get(url)

        with open(self.path_chunklist, 'wt') as f:
            f.write(r.text)

        return r.text

    def get_xmedia_ready(self, chunklist):
        """
        X-MEDIA-READY contains a value that is used to calculate IV for AES-128 and a URL
        to obtain AES-128 encryption key.
        """
        for line in chunklist.split('\n'):
            if line.split(':')[0] == '#EXT-X-MEDIA-READY':
                return line.split(':')[1]

        raise Exception("Could not find X-MEDIA-READY")

    def decrypt(self, source_text, key):
        result = ''
        while len(key) < len(source_text):
            key += key

        for n in range(0, len(source_text), 2):
            c = int(source_text[n:n+2], 16) ^ ord(key[(int(n / 2))])
            result = result + chr(c)

        return result

    def encrypt(self, source_text, key):
        result = ''

        while len(key) < len(source_text):
            key += key

        for i in range(0, len(source_text)):
            result += '%0.2x' % (ord(source_text[i]) ^ ord(key[i]))

        return result

    def get_aes_key(self, xmedia_ready):
        """
        Returns IV and 16-byte key which will be used to decrypt video chunks
        """
        decr = self.decrypt(xmedia_ready, XOR_KEY)
        print('Decrypted X-MEDIA-READY: %s' % decr)

        key = None
        iv = ''.join(['%0.2x' % ord(c) for c in decr[20:36]])

        key_url = 'https://play.boomstream.com/api/process/' + \
                  self.encrypt(decr[0:20] + self.token, XOR_KEY)

        print('key url = %s' % key_url)

        r = self.http_get(key_url)
        key = r.text
        print("IV = %s" % iv)
        print("Key = %s" % key)
        return iv, key

    def download_chunks(self, start_index, chunklist, iv, key):
        i = start_index
        
        # Convert the key to format suitable for openssl command-line tool
        hex_key = ''.join(['%0.2x' % ord(c) for c in key])

        index = 0
        for line in chunklist.split('\n'):
            if not line.startswith('https://'):
                continue
            if (index < i):
                index+=1
                continue    
            outf = os.path.join(self.chunks_dir, "%0.5d" % i) + ".ts"
            if os.path.exists(outf):
                i += 1
                print("Chunk #%s exists [%s]" % (i, outf))
                index+=1
                continue
            print("Downloading chunk #%s" % i)
            encrypted_chunk = self.http_get(line).content
            result = subprocess.run(
                ['openssl', 'aes-128-cbc', '-K', hex_key, '-iv', iv, '-d'],
                input=encrypted_chunk,
                capture_output=True
            )
            if result.returncode != 0:
                print("Could not decrypt chunk #%s: %s" % (i, result.stderr.decode('utf-8')))
                return i
            with open(outf, 'wb') as f:
                f.write(result.stdout)
            i += 1
            index+=1
            
        return -1

    def merge_chunks(self):
        """
        Merges all chunks into one file and encodes it to MP4
        """
        print("Merging chunks...")
        chunk_files = sorted(i for i in os.listdir(self.chunks_dir) if i.endswith('.ts'))
        with open(self.path_joined_ts, 'wb') as out_ts:
            for chunk_name in chunk_files:
                with open(os.path.join(self.chunks_dir, chunk_name), 'rb') as in_ts:
                    shutil.copyfileobj(in_ts, out_ts)
        print("Encoding to MP4")
        mp4_path = os.path.join(self.output_dir, '%s.mp4' % self.get_title())
        result = subprocess.run(
            ['ffmpeg', '-y', '-i', self.path_joined_ts, '-c', 'copy', mp4_path],
            capture_output=True
        )
        if result.returncode != 0:
            raise Exception("ffmpeg failed: %s" % result.stderr.decode('utf-8'))
        print("Saved MP4: %s" % mp4_path)

    def cleanup_artifacts(self):
        if self.args.keep_artifacts:
            print("Artifacts kept in: %s" % self.run_dir)
            return
        if os.path.exists(self.run_dir):
            shutil.rmtree(self.run_dir)
            print("Artifacts removed: %s" % self.run_dir)

    def get_title(self):
        title = self.config['entity']['title']
        # Make title safe for filesystem paths across platforms.
        title = re.sub(r'[\\/:*?"<>|]', '_', title)
        title = re.sub(r'\s+', ' ', title).strip()
        return title if title else 'video'

    def download_video(self, start_index):
        if self.args.use_cache and os.path.exists(self.path_html):
            page = open(self.path_html).read()
        else:
            r = self.http_get(self.args.url)

            with open(self.path_html, 'wt') as f:
                f.write(r.text)

            page = r.text

        self.config = self.get_boomstream_config(page)
        media_records = self.config.get('mediaData', {}).get('records')
        if media_records is not None and len(media_records) == 0:
            print("Video record is not available. Probably, the live streaming" \
                  "has not finished yet. Please, try to download once the translation" \
                  "is finished." \
                  "If you're sure that translation is finished, please create and issue" \
                  "in project github tracker and attach your boomstream.config.json file")
            return 1

        self.token = self.get_token()
        self.m3u8_url = self.get_m3u8_url()

        print("Token = %s" % self.token)
        print("Playlist: %s" % self.m3u8_url)

        playlist = self.get_playlist(self.m3u8_url)
        chunklist = self.get_chunklist(playlist)

        xmedia_ready = self.get_xmedia_ready(chunklist)

        print('X-MEDIA-READY: %s' % xmedia_ready)
        iv, key = self.get_aes_key(xmedia_ready)
        download_res = self.download_chunks(start_index, chunklist, iv, key)
        
        if download_res >= 0:
            print("Trying to rerun with start_index = #%s" % download_res)
            return download_res
        
        return -1

    def run(self):
        
        download_result = 0
        
        while download_result >= 0:
            download_result = self.download_video(download_result)
       
        self.merge_chunks()
        if not self.args.keep_artifacts:
            self.cleanup_artifacts()
        return 0

if __name__ == '__main__':
    app = App()
    sys.exit(app.run())