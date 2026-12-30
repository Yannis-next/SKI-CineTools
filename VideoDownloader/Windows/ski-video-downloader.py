import subtitle_tools
import importlib.metadata
from subtitle_tools import tooltip, help_button, install_shortcuts, add_footer
import native_dialogs as filedialog
import os, sys, re, json, shutil, signal, subprocess, threading, queue, tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
from urllib.parse import urlsplit, urljoin
from urllib.request import Request, urlopen
from urllib.error import URLError
from html.parser import HTMLParser
from html import unescape as html_unescape
import ssl, time, webbrowser, ipaddress
WIN=os.name=='nt'
BASE=Path(__file__).resolve().parent
CONFIG=Path.home()/'.ski-cinetools-video.json'
TOOLS='yt-dlp[default,deno,curl-cffi]'
APP_VERSION='1.6.5'
APP_URL='https://yannis-next.github.io/SKI-CineTools/'
YTDLP_RELEASE_URL='https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest'
UPDATE_CACHE=Path.home()/'.ski-cinetools-update-check.json'
CHECK_INTERVAL=24*60*60
DENO=Path(sys.executable).parent/('deno.exe' if WIN else 'deno')
# Use the console interpreter for child processes even when the GUI uses pythonw.
CLI_PYTHON=str(Path(sys.executable).with_name('python.exe')) if WIN and Path(sys.executable).name.lower()=='pythonw.exe' else sys.executable
YTDLP=[CLI_PYTHON,'-m','yt_dlp']
if DENO.is_file(): YTDLP+=['--js-runtimes','deno:'+str(DENO)]
# Windows and Linux both use a dedicated Python environment.
def version_key(value):
    """Numeric stable versions only; never suggest downgrading a nightly build."""
    if not isinstance(value,str) or not re.fullmatch(r'v?\d{1,4}(?:\.\d{1,4}){2,3}',value):
        return None
    parts=tuple(int(part) for part in value.lstrip('v').split('.'))
    return parts+(0,)*(4-len(parts))

def newer_version(candidate,installed):
    a,b=version_key(candidate),version_key(installed)
    return a is not None and b is not None and a>b

def installed_ytdlp():
    try: return importlib.metadata.version('yt-dlp')
    except importlib.metadata.PackageNotFoundError: return None

class PublishedVersionParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.capture=False; self.parts=[]; self.version=None
    def handle_starttag(self,tag,attrs):
        if tag=='span' and 'version' in dict(attrs).get('class','').split():
            self.capture=True; self.parts=[]
    def handle_data(self,data):
        if self.capture: self.parts.append(data)
    def handle_endtag(self,tag):
        if self.capture and tag=='span':
            self.capture=False
            match=re.fullmatch(r'Video Downloader v(\d+\.\d+\.\d+)', ''.join(self.parts).strip())
            if match: self.version=match[1]

def fetch_update_text(url):
    request=Request(url,headers={'User-Agent':'SKI-CineTools/'+APP_VERSION,'Accept':'application/json' if url==YTDLP_RELEASE_URL else 'text/html'})
    def read(context):
        with urlopen(request,timeout=5,context=context) as response:
            data=response.read(1024*1024+1)
        if len(data)>1024*1024: raise ValueError('Update response too large')
        return data.decode('utf-8')
    try: return read(ssl.create_default_context())
    except URLError as error:
        # Official Python on macOS may not have its certificate bundle set up.
        if not isinstance(error.reason,ssl.SSLCertVerificationError): raise
        import certifi
        return read(ssl.create_default_context(cafile=certifi.where()))

def check_available_updates(cache_path=UPDATE_CACHE,fetch=fetch_update_text,now=None):
    """At most one attempt per source per 24h; network errors stay silent."""
    now=time.time() if now is None else now
    try: cache=json.loads(cache_path.read_text(encoding='utf-8'))
    except (OSError,ValueError): cache={}
    if not isinstance(cache,dict): cache={}
    updates={}
    for key in ('yt-dlp','app'):
        last=cache.get(key)
        if isinstance(last,(float,int)) and 0<=now-last<CHECK_INTERVAL: continue
        cache[key]=now
        try:
            if key=='yt-dlp':
                current=installed_ytdlp()
                if version_key(current) is None: continue
                data=json.loads(fetch(YTDLP_RELEASE_URL))
                if data.get('draft') or data.get('prerelease'): continue
                latest=data.get('tag_name')
            else:
                current=APP_VERSION
                parser=PublishedVersionParser(); parser.feed(fetch(APP_URL)); parser.close()
                latest=parser.version
            if newer_version(latest,current): updates[key]=(current,latest)
        except Exception:
            # This optional check must never interfere with normal use.
            pass
        finally:
            try:
                # Separate from the user's download/subtitle settings.
                import tempfile
                with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=cache_path.parent,prefix='.ski-update-',delete=False) as handle:
                    temp=Path(handle.name); json.dump(cache,handle)
                try: os.replace(temp,cache_path)
                finally: temp.unlink(missing_ok=True)
            except OSError: pass
    return updates

def output_template(name=''):
    # UTF-8 byte limit leaves room for format IDs, subtitle suffixes and .part.
    name=re.sub(r'[\x00-\x1f<>:"/\\|?*]', '_', name.strip()).strip(' .')
    if name:
        name=re.sub(r'(?i)\.(mp4|mp3|mkv|webm|m4a|srt)$','',name).strip(' .')
    if name:
        name=name.encode('utf-8')[:100].decode('utf-8','ignore').rstrip(' .')
        if name: return name.replace('%','%%')+' [%(id).40B].%(ext)s'
    return '%(title).100B [%(id).40B].%(ext)s'

def download_args(u, folder, quality, langs, source, mode, filename=''):
    a=['--ignore-config','--no-playlist','--newline','--progress','--windows-filenames','--print','after_move:SKI_FINAL_FILE:%(filepath)s','--no-simulate','-P',folder,'-o',output_template(filename)]
    if quality=='MP3': a+=['-x','--audio-format','mp3']
    else:
        h=re.match(r'(\d+)p',quality); fmt=f'bv*[height<={h[1]}]+ba/b[height<={h[1]}]' if h else 'bv*+ba/b'
        a+=['-f',fmt,'--merge-output-format','mp4','--remux-video','mp4']
    if mode!='Χωρίς υπότιτλους':
        if source in ('Αυθεντικοί','Και οι δύο'): a+=['--write-subs']
        if source in ('Αυτόματοι','Αυτόματοι / Μεταφρασμένοι','Και οι δύο'): a+=['--write-auto-subs']
        a+=['--sub-langs',langs,'--sub-format','srt/vtt/best','--convert-subs','srt']
        if mode=='Μόνο SRT': a+=['--skip-download']
        if mode=='SRT και ενσωμάτωση': a+=['--embed-subs']
    return YTDLP+a+['--',u]

# Fallback is deliberately limited to extraction failures on public webpages.
# It must not retry a transfer/post-processing failure or work around access controls.
MEDIA_EXTENSIONS={'.m3u8','.mpd','.mp4','.webm','.mov','.m4v','.m4a','.mp3'}
EXTRACTION_FAILURE=re.compile(r'unable to extract|unsupported url|no video (?:could be )?found|could not find (?:a |any )?video|unable to find (?:a |any )?video|no embeds? found',re.I)
ACCESS_FAILURE=re.compile(r'\bdrm\b|\b(?:401|403|407|429|451)\b|sign[ -]?in|log[ -]?in|login|password|paywall|subscription|members.only|not available in your|geo.restrict|geo.block|age.restrict|private video|permission denied|certificate verify|captcha|rate.limit|access denied|forbidden|unauthorized|authentication|timed? out|connection (?:refused|reset)|network is unreachable',re.I)
TRANSFER_STARTED=re.compile(r'^\[(?:download|Merger|ExtractAudio|VideoRemuxer|VideoConvertor|EmbedSubtitle|SubtitlesConvertor|Fixup\w*)\]|^\[info\].*(?:Writing|Downloading|already (?:been )?downloaded)|^SKI_FINAL_FILE:',re.I)
AD_URL=re.compile(r'(?:^|[./_?&=\-])(?:ads?|advertising|advertisement|preroll|midroll|postroll|vast|vpaid|doubleclick|googlesyndication|googleadservices|adserver|adservice|adnxs)(?:$|[./_?&=\-])',re.I)
PLAYER_URL=re.compile(r'(?:^|[/._\-])(?:embed|player|video|videoplayer)(?:$|[/._?\-])',re.I)
GENERIC_OPTIONS=['--ies','generic,default']


def media_url(value,base=''):
    """Resolve public HTTP(S) links without treating arbitrary code as a URL."""
    if not isinstance(value,str): return None
    value=value.strip()
    if not value or len(value)>8192 or any(c.isspace() or ord(c)<32 or c in '\"\'<>`{}\\' for c in value): return None
    try:
        u=urlsplit(urljoin(base,value)); host=u.hostname
        if u.scheme not in ('http','https') or not host or u.username or u.password: return None
        if AD_URL.search(host+u.path+'?'+u.query): return None
        # Ignore obvious local addresses advertised in untrusted markup.
        if host=='localhost' or host.endswith(('.localhost','.local')): return None
        try:
            if not ipaddress.ip_address(host).is_global: return None
        except ValueError: pass
        return u._replace(fragment='').geturl()
    except (ValueError,TypeError): return None


def is_direct_media(url):
    try: return Path(urlsplit(url).path.lower()).suffix in MEDIA_EXTENSIONS
    except ValueError: return False


# Player configurations frequently put streams in inline JavaScript/JSON rather
# than in a <video> element. Read literals only; never execute site scripts.
SCRIPT_URL=re.compile(r"""(?:https?:)?//[^\s"'`<>\\]+""",re.I)
SCRIPT_MEDIA_KEY=re.compile(r"""(?ix)(?<![\w$-])["']?(?:file|src|source|url|hls(?:_?url)?|dash(?:_?url)?|stream(?:_?url)?|video_?(?:url|src|source|file)|content_?url|manifest(?:_?url)?|playlist(?:_?url)?)["']?\s*[:=]\s*(["'`])([^\r\n"'`<>]+)\1""")
AD_KEY=re.compile(r"""(?i)(?:\b(?:ad(?:s|tag|url|source|video|file|_\w+)?|preroll|midroll|postroll|vast|vpaid|advert\w*)["']?\s*[:=]\s*["'`]?)$""")
# Kwik player publishes its primary content URL in data-kwik_source.
KWIK_SOURCE_ATTRS={'data-kwik_source','data-kwik-source'}
MEDIA_CONFIG_ATTRS={'data-hls','data-dash','data-m3u8','data-mpd','data-stream','data-stream-url','data-video-url','data-video-source','data-video-src','data-file','data-source','data-player-config','data-config','data-src','data-url','data-video'}


def decode_player_literals(value):
    value=html_unescape(value).replace(r'\/', '/')
    # Decode only printable ASCII escapes commonly used in serialised URLs.
    def decode(match):
        n=int(match.group(1) or match.group(2),16)
        return chr(n) if 32<=n<127 else match.group(0)
    return re.sub(r'\\u([0-9a-fA-F]{4})|\\x([0-9a-fA-F]{2})',decode,value)


def script_media_urls(raw,base,allow_unlabelled=False):
    """Return direct literal media URLs, not code, API guesses or arbitrary links."""
    if not isinstance(raw,str) or len(raw)>6*1024*1024: return []
    raw=decode_player_literals(raw)
    result=[]
    def add(value):
        url=media_url(value,base)
        # Do not mistake independent audio tracks for the video player source.
        try: ext=Path(urlsplit(url or '').path.lower()).suffix
        except ValueError: return
        if url and ext in {'.m3u8','.mpd','.mp4','.webm','.mov','.m4v'} and url not in result: result.append(url)
    # Explicit file/src/streamUrl properties work on normal article pages, too.
    for match in SCRIPT_MEDIA_KEY.finditer(raw):
        add(match.group(2))
    # Only for a known player page (or an explicit player-config attribute),
    # also recognise quoted absolute or protocol-relative media literals.
    if allow_unlabelled:
        for match in SCRIPT_URL.finditer(raw):
            value=match.group(0).rstrip(';,)]}')
            if AD_KEY.search(raw[max(0,match.start()-120):match.start()]): continue
            add(value)
    return result


class MediaPageParser(HTMLParser):
    """Video metadata, player frames, media elements and literal player config."""
    def __init__(self,base,embedded=False):
        super().__init__(convert_charrefs=True)
        self.base=base; self.embedded=embedded; self.candidates=[]
        self.json_parts=None; self.script_parts=None; self.video_depth=0
        self.player_page=bool(PLAYER_URL.search(urlsplit(base).path))

    def add(self,value,priority):
        url=media_url(value,self.base)
        if not url or url==media_url(self.base): return
        self.candidates.append((priority,url))

    def snippet(self,value):
        # Some sites expose copyable iframe HTML as escaped text or input values.
        if self.embedded or not isinstance(value,str) or len(value)>100000: return
        if not re.search(r'<(?:iframe|video|source)\b',value,re.I): return
        nested=MediaPageParser(self.base,embedded=True)
        nested.feed(value); nested.close(); self.candidates.extend(nested.candidates)

    def handle_starttag(self,tag,attrs):
        a={k:(v or '') for k,v in attrs}
        if tag=='meta':
            key=(a.get('property') or a.get('name') or a.get('itemprop') or '').lower()
            if key in ('og:video','og:video:url','og:video:secure_url','twitter:player','twitter:player:stream','embedurl') or key=='contenturl' and is_direct_media(a.get('content','')):
                self.add(a.get('content'),0)
        elif tag=='iframe':
            raw=a.get('data-src') or a.get('src') or ''
            if PLAYER_URL.search(raw) or 'allowfullscreen' in a or 'allow' in a and re.search(r'picture-in-picture|autoplay',a['allow'],re.I):
                self.add(raw,1)
        elif tag=='video':
            self.video_depth+=1
            self.add(a.get('src') or a.get('data-src'),2)
        elif tag=='source' and (self.video_depth or a.get('type','').lower().startswith('video/')):
            self.add(a.get('src') or a.get('data-src'),2)
        elif tag=='script':
            if a.get('type','').split(';',1)[0].strip().lower()=='application/ld+json':
                self.json_parts=[]
            elif not a.get('src'):
                self.script_parts=[]
        elif tag in ('input','button','textarea','div'):
            for k in ('value','data-clipboard-text','data-embed','data-embed-code'):
                if k in a: self.snippet(a[k])
        for k in sorted(KWIK_SOURCE_ATTRS.intersection(a)):
            # This is the player source itself, not the independent ad configuration.
            raw=decode_player_literals(a[k]); url=media_url(raw,self.base)
            if url and is_direct_media(url): self.add(url,2)
        if tag in ('video','source','div','script','iframe'):
            for k in sorted(MEDIA_CONFIG_ATTRS.intersection(a)):
                raw=decode_player_literals(a[k])
                if k in ('data-config','data-player-config','data-video'):
                    for url in script_media_urls(raw,self.base,allow_unlabelled=True): self.add(url,3)
                url=media_url(raw,self.base)
                if url and is_direct_media(url): self.add(url,3)

    def handle_endtag(self,tag):
        if tag=='video': self.video_depth=max(0,self.video_depth-1)
        if tag=='script' and self.json_parts is not None:
            raw=''.join(self.json_parts); self.json_parts=None
            try: self.video_json(json.loads(raw))
            except (ValueError,TypeError,RecursionError): pass
        if tag=='script' and self.script_parts is not None:
            raw=''.join(self.script_parts); self.script_parts=None
            for url in script_media_urls(raw,self.base,allow_unlabelled=self.player_page): self.add(url,3)

    def handle_data(self,data):
        if self.json_parts is not None: self.json_parts.append(data)
        elif self.script_parts is not None: self.script_parts.append(data)
        else: self.snippet(data)

    def video_json(self,node):
        if isinstance(node,list):
            for item in node: self.video_json(item)
        elif isinstance(node,dict):
            types=node.get('@type',[])
            if isinstance(types,str): types=[types]
            if isinstance(types,list) and any(isinstance(t,str) and t.rsplit('/',1)[-1]=='VideoObject' for t in types):
                self.add(node.get('embedUrl'),0); self.add(node.get('contentUrl'),0)
            for value in node.values():
                if isinstance(value,(list,dict)): self.video_json(value)


def discover_media(html,page_url):
    parser=MediaPageParser(page_url); parser.feed(html); parser.close()
    # Prefer explicit metadata to generic iframes, then to <video>/<source>
    # and finally literals found in player configuration.
    # An embed and a direct stream for the same page are separate alternatives.
    groups={False:{},True:{}}
    for priority,url in parser.candidates:
        group=groups[is_direct_media(url)]; group[url]=min(priority,group.get(url,priority))
    result=[]
    for direct,group in groups.items():
        if not group: continue
        best=min(group.values()); choices=[u for u,p in group.items() if p==best]
        # Many pages publish identical http/https metadata. Prefer HTTPS.
        keys={}
        for u in choices:
            parts=urlsplit(u); key=(parts.netloc,parts.path,parts.query)
            if key not in keys or parts.scheme=='https': keys[key]=u
        result.append((direct,list(keys.values())))
    return result


def fetch_media_page(url,referer=None):
    headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36','Accept':'text/html,application/xhtml+xml'}
    if referer: headers['Referer']=referer
    request=Request(url,headers=headers)
    def read(context):
        with urlopen(request,timeout=10,context=context) as response:
            if response.headers.get_content_type() not in ('text/html','application/xhtml+xml'):
                return '',response.geturl()
            data=response.read(6*1024*1024+1)
            if len(data)>6*1024*1024: raise ValueError('HTML exceeds 6 MiB')
            return data.decode(response.headers.get_content_charset() or 'utf-8',errors='replace'),response.geturl()
    try: return read(ssl.create_default_context())
    except URLError as error:
        if not isinstance(error.reason,ssl.SSLCertVerificationError): raise
        import certifi
        return read(ssl.create_default_context(cafile=certifi.where()))


class AttemptResult:
    def __init__(self,code,lines):
        self.code=code; self.lines=lines
    @property
    def retryable(self):
        errors=[line for line in self.lines if line.lstrip().startswith('ERROR:')]
        return bool(self.code and errors and any(EXTRACTION_FAILURE.search(line) for line in errors)
                    and not any(ACCESS_FAILURE.search(line) for line in self.lines if line.lstrip().startswith(('ERROR:','WARNING:')))
                    and not any(TRANSFER_STARTED.search(line) for line in self.lines))


def emit_media(line): print(line,flush=True)


def media_attempt(args):
    opts={'creationflags':subprocess.CREATE_NO_WINDOW} if WIN else {}
    with subprocess.Popen(YTDLP+args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          encoding='utf-8',errors='replace',**opts) as proc:
        # Keep relevant signals, not every progress line in memory.
        lines=[]; started=False
        for line in proc.stdout:
            line=line.rstrip('\r\n'); emit_media(line)
            if TRANSFER_STARTED.search(line) and not started: lines.append(line); started=True
            if line.lstrip().startswith(('ERROR:','WARNING:')): lines.append(line)
        return AttemptResult(proc.wait(),lines)


class MediaAccessError(RuntimeError):
    pass


def generic_probe(url,referer=None):
    opts={'creationflags':subprocess.CREATE_NO_WINDOW} if WIN else {}
    command=YTDLP+['--ignore-config',*GENERIC_OPTIONS,'--simulate','--dump-single-json','--yes-playlist','--playlist-end','2','--socket-timeout','10']
    if referer: command+=['--add-headers','Referer:'+referer]
    command+=['--',url]
    try:
        result=subprocess.run(command,stdin=subprocess.DEVNULL,capture_output=True,encoding='utf-8',errors='replace',timeout=40,**opts)
        if ACCESS_FAILURE.search(result.stderr):
            for line in result.stderr.splitlines(): emit_media(line)
            raise MediaAccessError('Η γενική ανάλυση συνάντησε περιορισμό πρόσβασης ή δικτύου.')
        if result.returncode:
            for line in result.stderr.splitlines(): emit_media(line)
            return None
        data=json.loads(result.stdout)
        if not isinstance(data,dict): return None
        # Never choose the first of several videos (which could be an ad).
        if data.get('_type') in ('playlist','multi_video') or 'entries' in data:
            entries=data.get('entries') or []
            if len(entries)!=1 or not isinstance(entries[0],dict) or (data.get('playlist_count') or 0)>1:
                emit_media('! Ο γενικός extractor βρήκε πολλά ή μη σαφή αποτελέσματα. Δεν επιλέγεται αυτόματα κάποιο βίντεο.')
                return None
            data=entries[0]
        if data.get('has_drm'): raise MediaAccessError('Η πηγή προστατεύεται με DRM.')
        if not (data.get('formats') or data.get('url')): return None
        formats=data.get('formats') or []
        if formats and all(isinstance(f,dict) and f.get('has_drm') for f in formats): raise MediaAccessError('Η πηγή προστατεύεται με DRM.')
        title=str(data.get('title') or 'Άγνωστος τίτλος')[:300]
        duration=data.get('duration_string') or data.get('duration') or 'άγνωστη'
        return {'title':title,'duration':str(duration)[:60]}
    except (OSError,ValueError,TypeError,subprocess.TimeoutExpired) as error:
        emit_media('! Η γενική ανάλυση δεν ολοκληρώθηκε: '+str(error)); return None


def confirm_generic(info):
    # The parent asks the user; a decline or closed pipe is not a download.
    emit_media('SKI_CONFIRM_GENERIC:'+json.dumps(info,ensure_ascii=False))
    try: return sys.stdin.readline().strip()=='yes'
    except (OSError,AttributeError): return False


def run_media_fallback(kind,args,attempt=media_attempt,fetch=fetch_media_page,probe=generic_probe,confirm=confirm_generic,emit=emit_media):
    """Preserve all original yt-dlp options, and make only bounded retries."""
    if len(args)<2 or args[-2]!='--': return 2
    original=args[-1]; options=args[:-2]
    result=attempt(args)
    if not result.retryable or is_direct_media(original) or not media_url(original): return result.code
    emit('\n↻ Η αρχική ανάλυση απέτυχε. Αναζήτηση εναλλακτικού βίντεο…')
    visited={media_url(original)}; pages=[(original,None)]; generic_targets=[(original,None)]; tried=0
    # One page plus at most one discovered embed; never crawl a website.
    while pages and tried<3:
        page,page_referer=pages.pop(0)
        if page!=original: emit('↻ Ανάγνωση κώδικα του ενσωματωμένου player…')
        try: html,final_url=fetch(page,page_referer); groups=discover_media(html,final_url)
        except (OSError,ValueError,LookupError,RecursionError) as error:
            emit('! Δεν ήταν δυνατή η ανάγνωση της σελίδας: '+str(error))
            if ACCESS_FAILURE.search(str(error)): return result.code
            continue
        for direct,choices in groups:
            if len(choices)>1:
                emit('! Βρέθηκαν περισσότερες από μία πιθανές πηγές. Επίλεξε το σωστό URL από την αναφορά:')
                for candidate in choices[:10]: emit('  '+candidate)
                # Do not silently substitute a second source when the intended video is unclear.
                return result.code
            choices=[u for u in choices if u not in visited]
            if not choices: continue
            candidate=choices[0]; visited.add(candidate); tried+=1
            method='απευθείας ροή/αρχείο' if direct else 'ενσωματωμένο βίντεο'
            emit(f'↻ Δοκιμή ({method}): {candidate}')
            # Preserve the page referrer, without leaking query parameters cross-origin.
            ref=urlsplit(final_url); target=urlsplit(candidate)
            referer=ref._replace(fragment='',query=ref.query if ref.netloc==target.netloc else '').geturl()
            result=attempt(options+['--playlist-items','1','--add-headers','Referer:'+referer,'--',candidate])
            if not result.retryable:
                if result.code==0: emit('✓ Χρησιμοποιήθηκε εναλλακτική πηγή.')
                return result.code
            if not direct and page==original:
                pages.append((candidate,referer)); generic_targets.insert(0,(candidate,referer))
            if tried>=3: break
    for target,referer in generic_targets:
        emit(f'↻ Δοκιμή γενικής ανάλυσης yt-dlp (generic extractor): {target}')
        try: info=probe(target,referer)
        except MediaAccessError as error:
            emit('! '+str(error)); return result.code
        if not info: continue
        if kind=='download' and not confirm(info):
            emit('Η εναλλακτική λήψη δεν εγκρίθηκε.'); return result.code
        # Probe found one result; cap any re-extraction at one item.
        ref_options=['--add-headers','Referer:'+referer] if referer else []
        result=attempt(options+GENERIC_OPTIONS+['--playlist-items','1']+ref_options+['--',target])
        if result.code==0: emit('✓ Χρησιμοποιήθηκε ο γενικός extractor.')
        return result.code
    emit('! Δεν εντοπίστηκε αξιοποιήσιμη ροή. Δοκίμασε απευθείας URL .m3u8, .mpd ή .mp4 αν το διαθέτεις.')
    return result.code


def update_tools():
    """Run in a separate process: the GUI can cancel the whole process tree."""
    packages=('pip','yt-dlp','deno','curl-cffi','yt-dlp-ejs')
    def versions():
        result={}
        for name in packages:
            try: result[name]=importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError: result[name]=None
        return result
    def emit(message):
        print(message,flush=True)
    before=versions()
    warnings=False
    def run_command(args):
        nonlocal warnings
        opts={'creationflags':subprocess.CREATE_NO_WINDOW} if WIN else {}
        cmd=[CLI_PYTHON,*args]
        emit('SKI_UPDATE_DETAIL:'+subprocess.list2cmdline(cmd))
        with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              encoding='utf-8',errors='replace',**opts) as proc:
            for line in proc.stdout:
                if 'WARNING:' in line: warnings=True
                emit('SKI_UPDATE_DETAIL:'+line.rstrip('\r\n'))
            return proc.wait()
    def install(package):
        return run_command(['-m','pip','--disable-pip-version-check','install','--upgrade',package])
    def report(names):
        after=versions()
        for name in names:
            old,new=before[name],after[name]
            if not new: emit(f'! {name}: Δεν βρέθηκε')
            elif not old: emit(f'✓ {name}: Εγκαταστάθηκε ({new})')
            elif new!=old: emit(f'✓ {name}: Ενημερώθηκε ({old} → {new})')
            else: emit(f'✓ {name}: Ήδη ενημερωμένο ({new})')
        return after
    try:
        emit('1/2 — Έλεγχος και ενημέρωση pip…')
        # Never bootstrap or upgrade packages in the system Python.
        if sys.prefix == sys.base_prefix:
            emit('! Δεν βρέθηκε το ιδιωτικό περιβάλλον Python της εφαρμογής. Εκτελέστε ξανά τον εγκαταστάτη.')
            return 1
        probe=['-m','pip','--version']
        if run_command(probe):
            emit('! Το pip λείπει ή δεν λειτουργεί. Αυτόματη αποκατάσταση…')
            code=run_command(['-m','ensurepip','--upgrade'])
            if code:
                emit(f'! Η αποκατάσταση pip απέτυχε ({code}). Εκτελέστε ξανά τον εγκαταστάτη. Δεν ενημερώθηκαν τα υπόλοιπα εργαλεία.')
                return code
            code=run_command(probe)
            if code:
                emit(f'! Το pip δεν λειτουργεί μετά την αποκατάσταση ({code}). Εκτελέστε ξανά τον εγκαταστάτη.')
                return code
            emit('✓ Το pip αποκαταστάθηκε.')
        code=install('pip')
        if code:
            emit(f'! Η ενημέρωση pip απέτυχε ({code}). Δεν ξεκίνησε η ενημέρωση των υπόλοιπων εργαλείων.')
            return code
        report(('pip',))
        emit('2/2 — Έλεγχος και ενημέρωση εργαλείων…')
        code=install(TOOLS)
        if code:
            emit(f'! Η ενημέρωση εργαλείων απέτυχε ({code}).')
            return code
        after=report(packages[1:])
        ffmpeg=shutil.which('ffmpeg')
        deno=str(DENO) if DENO.is_file() else shutil.which('deno')
        emit('✓ FFmpeg: Διαθέσιμο' if ffmpeg else '! FFmpeg: Δεν βρέθηκε στο PATH')
        emit('✓ Deno: Βρέθηκε εκτελέσιμο' if deno else '! Deno: Δεν βρέθηκε εκτελέσιμο')
        if warnings: emit('! Υπάρχουν προειδοποιήσεις — δες την αναλυτική αναφορά.')
        if not all(after.values()) or not ffmpeg or not deno:
            emit('Η ενημέρωση ολοκληρώθηκε, αλλά λείπουν εργαλεία. Δες την αναφορά.')
            return 1
        emit('Ο έλεγχος και η ενημέρωση ολοκληρώθηκαν επιτυχώς.')
        return 0
    except OSError as e:
        emit('! Αδυναμία εκκίνησης ενημέρωσης: '+str(e))
        return 1


def install_windows_window_icons(root):
    """Apply native icons to mapped Windows windows (Tk 8.6 fallback)."""
    if not WIN or not (BASE/'ski.ico').is_file():
        return
    try:
        import ctypes as C
        from ctypes import wintypes as W
        u=C.WinDLL('user32',use_last_error=True)
        u.GetAncestor.argtypes=[W.HWND,W.UINT]
        u.GetAncestor.restype=W.HWND
        u.LoadImageW.argtypes=[W.HINSTANCE,W.LPCWSTR,W.UINT,C.c_int,C.c_int,W.UINT]
        u.LoadImageW.restype=W.HANDLE
        u.GetSystemMetrics.argtypes=[C.c_int]
        u.GetSystemMetrics.restype=C.c_int
        u.SendMessageW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM]
        u.SendMessageW.restype=C.c_ssize_t
    except (AttributeError,OSError):
        return
    icon_path=str(BASE/'ski.ico')
    # Keep one native HICON per size for the process lifetime. Reuse it for
    # every window; do not destroy icons while Windows may still draw them.
    handles={}

    def apply(window,attempt=1):
        try:
            if not window.winfo_exists():
                return
            if not window.winfo_ismapped():
                if attempt<5:
                    window.after(500,lambda: apply(window,attempt+1))
                return
            try:
                window.iconbitmap(icon_path)
            except tk.TclError:
                pass
            child=window.winfo_id()
            hwnd=u.GetAncestor(child,2) or child  # GA_ROOT, Tk's wrapper HWND
            for kind,mx,my in ((0,49,50),(1,11,12)):
                size=(u.GetSystemMetrics(mx),u.GetSystemMetrics(my))
                if size not in handles:
                    handle=u.LoadImageW(None,icon_path,1,*size,0x10)
                    if handle:
                        handles[size]=handle
                handle=handles.get(size)
                if handle:
                    u.SendMessageW(hwnd,0x80,kind,handle)  # WM_SETICON
        except (tk.TclError,OSError,ValueError,TypeError):
            # Icon failure must never prevent using the application.
            pass

    def on_map(event):
        window=event.widget
        if not isinstance(window,tk.Toplevel):
            return
        if not window.title().startswith('SKI CineTools'):
            return  # Ignore tooltips and unrelated dialogs.
        if getattr(window,'_ski_native_icon_pending',False):
            return
        window._ski_native_icon_pending=True
        def apply_mapped():
            try:
                window._ski_native_icon_pending=False
                apply(window)
            except tk.TclError:
                pass
        window.after(300,apply_mapped)

    root.bind_all('<Map>',on_map,add='+')
    root.after(300,lambda: apply(root))


def main():
    if WIN:
        # Shortcuts can be launched before Explorer sees updated winget PATH.
        import ctypes, winreg
        try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('SKICineTools.VideoDownloader')
        except (AttributeError, OSError): pass
        paths=[os.environ.get('PATH','')]
        for hive,key in ((winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'),(winreg.HKEY_CURRENT_USER,'Environment')):
            try:
                with winreg.OpenKey(hive,key) as k: paths.append(os.path.expandvars(winreg.QueryValueEx(k,'Path')[0]))
            except OSError: pass
        if os.environ.get('LOCALAPPDATA'): paths.append(str(Path(os.environ['LOCALAPPDATA'])/'Microsoft'/'WinGet'/'Links'))
        os.environ['PATH']=os.pathsep.join(paths)
    root=tk.Tk(); root.title('SKI CineTools – Video Downloader v'+APP_VERSION); root.geometry('880x750'); root.minsize(700,660); install_shortcuts(root)
    icon=tk.PhotoImage(file=str(BASE/'ski.png')); root.iconphoto(True,icon)
    if WIN and (BASE/'ski.ico').is_file():
        try: root.iconbitmap(default=str(BASE/'ski.ico'))
        except tk.TclError: pass
        install_windows_window_icons(root)
    f=ttk.Frame(root,padding=15); f.pack(fill='both',expand=True); f.columnconfigure(1,weight=1); f.rowconfigure(10,weight=1)
    default=Path.home()/'Downloads'
    if not WIN:
        try: default=Path(subprocess.check_output(['xdg-user-dir','DOWNLOAD'],text=True).strip())
        except (OSError,subprocess.CalledProcessError): pass
    try: settings=json.loads(CONFIG.read_text(encoding='utf-8'))
    except (OSError,ValueError): settings={}
    url=tk.StringVar(); filename=tk.StringVar(); folder=tk.StringVar(value=settings.get('folder',str(default))); quality=tk.StringVar(value='Βέλτιστη (MP4)'); langs=tk.StringVar(value='en-orig'); source=tk.StringVar(value='Και οι δύο'); mode=tk.StringVar(value='Χωρίς υπότιτλους'); status=tk.StringVar(value='Έτοιμο'); progress=tk.DoubleVar(); events=queue.Queue(); p=None; job=None; cancelled=False; last_video=''; last_srt=''; pending_video=''
    def save():
        try: CONFIG.write_text(json.dumps({'folder':folder.get()},ensure_ascii=False),encoding='utf-8')
        except OSError: pass
    def paste():
        try: url.set(root.clipboard_get().strip())
        except tk.TclError: pass
    def browse():
        v=filedialog.askdirectory(initialdir=folder.get(),parent=root);
        if v: folder.set(v); save()
    def open_folder():
        try:
            if WIN: os.startfile(folder.get())
            elif sys.platform=='darwin': subprocess.Popen(['open',folder.get()])
            else: subprocess.Popen(['xdg-open',folder.get()])
        except OSError as e: messagebox.showerror('Σφάλμα',str(e))
    def field(row,label,var,hint,values=None):
        lab=ttk.Label(f,text=label); lab.grid(row=row,column=0,sticky='w',pady=5); tooltip(lab,hint)
        w=ttk.Combobox(f,textvariable=var,values=values,state='readonly') if values else ttk.Entry(f,textvariable=var)
        w.grid(row=row,column=1,sticky='ew',padx=8,pady=5); return tooltip(w,hint)
    field(0,'URL',url,'Διεύθυνση του βίντεο ή της σελίδας που το περιέχει.'); help_button(f,'Επικόλληση',paste,'Επικολλά τη διεύθυνση από το πρόχειρο.').grid(row=0,column=2)
    field(1,'Φάκελος',folder,'Φάκελος όπου θα αποθηκευτούν τα αρχεία.'); help_button(f,'Επιλογή…',browse,'Επιλέγει φάκελο αποθήκευσης.').grid(row=1,column=2)
    field(2,'Όνομα (προαιρετικό)',filename,'Σύντομο προσωπικό όνομα αρχείου. Αν μείνει κενό χρησιμοποιείται ο τίτλος.'); help_button(f,'Αυτόματο',lambda:filename.set(''),'Καθαρίζει το όνομα ώστε να δημιουργηθεί αυτόματα από τον τίτλο.').grid(row=2,column=2)
    field(3,'Ποιότητα',quality,'Μέγιστη επιθυμητή ανάλυση ή μόνο ήχος MP3. Εξαρτάται από τα διαθέσιμα formats.',['Βέλτιστη (MP4)','1080p (MP4)','720p (MP4)','480p (MP4)','MP3'])
    field(4,'Υπότιτλοι',mode,'Επιλογή λήψης διαθέσιμων υποτίτλων, ξεχωριστά σε SRT ή και ενσωμάτωση στο βίντεο.',['Χωρίς υπότιτλους','SRT μαζί με βίντεο','SRT και ενσωμάτωση','Μόνο SRT'])
    field(5,'Προέλευση',source,'Αυθεντικοί ή αυτόματα παραγόμενοι υπότιτλοι από την πλατφόρμα, όπου υπάρχουν.',['Αυθεντικοί','Αυτόματοι / Μεταφρασμένοι','Και οι δύο'])
    lang_widget=field(6,'Γλώσσες (π.χ. en-orig)',langs,'Προεπιλογή en-orig: πρωτότυποι αγγλικοί υπότιτλοι, όπου υπάρχουν. Αν δεν διατίθενται, δοκιμάστε en ή τους κωδικούς της Ανάλυσης URL. Πολλοί κωδικοί χωρίζονται με κόμμα.',['en-orig','en','el','el,en','fr','it','de','es','pt','ru','tr','ar','ja','ko','zh-Hans']); lang_widget.config(state='normal')
    info_area=ttk.Frame(f); info_area.grid(row=7,column=0,columnspan=3,sticky='ew',pady=5)
    info=ttk.Label(info_area,text='Ανάλυση URL: εμφανίζει τίτλο, διάρκεια, αναλύσεις και γλώσσες.',wraplength=730); info.pack(anchor='w')
    update_notices={}; notice_update_button=None; noticed_ytdlp=None
    def show_update_notices(updates):
        nonlocal notice_update_button,noticed_ytdlp
        for key,(old,new) in updates.items():
            if key=='yt-dlp':
                old=installed_ytdlp()
                if not newer_version(new,old): continue
                noticed_ytdlp=new
            banner=ttk.Frame(info_area,padding=(0,3)); banner.pack(fill='x')
            update_notices[key]=banner
            label='yt-dlp' if key=='yt-dlp' else 'SKI CineTools'
            ttk.Label(banner,text=f'↻ Νέα έκδοση {label}: {old} → {new}',wraplength=390).pack(side='left',fill='x',expand=True)
            if key=='yt-dlp':
                notice_update_button=ttk.Button(banner,text='Ενημέρωση τώρα',command=lambda:action('update'))
                notice_update_button.pack(side='left',padx=4)
                if p is not None: notice_update_button.config(state='disabled')
            else:
                ttk.Button(banner,text='Σελίδα λήψης',command=lambda:webbrowser.open(APP_URL)).pack(side='left',padx=4)
            ttk.Button(banner,text='Αργότερα',command=banner.pack_forget).pack(side='left')
    def start_update_check():
        def worker():
            try: updates=check_available_updates()
            except Exception: return
            if updates: events.put(('available_updates',updates))
        threading.Thread(target=worker,daemon=True).start()
    controls=ttk.Frame(f); controls.grid(row=8,column=0,columnspan=3,sticky='ew',pady=8)
    ttk.Progressbar(f,variable=progress,maximum=100).grid(row=9,column=0,columnspan=3,sticky='ew')
    log=tk.Text(f,height=12,wrap='word',state='disabled'); log.grid(row=10,column=0,columnspan=3,sticky='nsew',pady=8)
    scrollbar=ttk.Scrollbar(f,orient='vertical',command=log.yview); scrollbar.grid(row=10,column=3,sticky='ns',pady=8); log.configure(yscrollcommand=scrollbar.set)
    tooltip(log,'Αναφορά ανάλυσης και λήψης. Ctrl+A: επιλογή όλων, Ctrl+C: αντιγραφή (Command στο macOS).')
    update_details=[]; update_summary=''; details_visible=False
    def toggle_update_details():
        nonlocal details_visible
        details_visible=not details_visible
        log.config(state='normal'); log.delete('1.0','end'); log.insert('end',update_summary)
        if details_visible:
            log.insert('end','\n--- Αναλυτική αναφορά ενημέρωσης ---\n'+''.join(update_details))
        log.config(state='disabled'); log.see('end')
        details_btn.config(text='Συνοπτική αναφορά' if details_visible else 'Αναλυτική αναφορά')
    details_btn=help_button(f,'Αναλυτική αναφορά',toggle_update_details,'Εμφανίζει τα πλήρη μηνύματα του pip ή επιστρέφει στη συνοπτική αναφορά.')
    details_btn.grid(row=12,column=2,sticky='e',pady=2); details_btn.grid_remove()
    def copy_log():
        root.clipboard_clear(); root.clipboard_append(log.get('1.0','end-1c')); status.set('Η αναφορά αντιγράφηκε.')
    help_button(f,'Αντιγραφή αναφοράς',copy_log,'Αντιγράφει ολόκληρη την αναφορά στο πρόχειρο.').grid(row=13,column=2,sticky='e',pady=4)
    ttk.Label(f,textvariable=status,wraplength=730).grid(row=11,column=0,columnspan=3,sticky='w')
    add_footer(f,14,4)
    def valid_url():
        u=url.get().strip(); v=urlsplit(u)
        if v.scheme not in ('http','https') or not v.hostname: raise ValueError('Δώσε έγκυρο URL HTTP/HTTPS.')
        return u
    def run(args,kind):
        nonlocal p,job,cancelled,pending_video,update_summary,details_visible
        if p is not None: return
        opts={'creationflags':subprocess.CREATE_NO_WINDOW} if WIN else {'start_new_session':True}
        if kind in ('inspect','download'):
            args=[CLI_PYTHON,'-u',str(BASE/'ski-video-downloader.py'),'--media-worker',kind,*args[len(YTDLP):]]
        p=subprocess.Popen(args,stdin=subprocess.PIPE if kind in ('inspect','download') else subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',env={**os.environ,'PYTHONIOENCODING':'utf-8','PATH':str(Path(sys.executable).parent)+os.pathsep+os.environ.get('PATH','')},**opts)
        update_details.clear(); update_summary=''; details_visible=False; details_btn.grid_remove(); details_btn.config(text='Αναλυτική αναφορά')
        job=kind; cancelled=False; pending_video=''; progress.set(0); log.config(state='normal'); log.delete('1.0','end'); log.config(state='disabled'); status.set('Εκτέλεση…')
        for b in buttons: b.config(state='disabled')
        if notice_update_button is not None: notice_update_button.config(state='disabled')
        stop_btn.config(state='normal')
        def worker(proc):
            for line in proc.stdout: events.put(('line',line))
            events.put(('done',proc.wait()))
        threading.Thread(target=worker,args=(p,),daemon=True).start()
    def action(kind):
        try:
            if kind=='update':
                if p is not None: return
                if messagebox.askyesno('Έλεγχος και ενημέρωση','Έλεγχος και ενημέρωση pip, yt-dlp, Deno και curl-cffi;'): run([CLI_PYTHON,'-u',str(BASE/'ski-video-downloader.py'),'--update-tools-worker'],'update')
                return
            u=valid_url()
            if kind=='inspect': run(YTDLP+['--ignore-config','--no-playlist','--skip-download','--print','Τίτλος: %(title)s | Διάρκεια: %(duration_string)s','--list-formats','--list-subs','--',u],kind); return
            if not Path(folder.get()).is_dir(): raise ValueError('Επίλεξε υπάρχοντα φάκελο.')
            if mode.get()!='Χωρίς υπότιτλους' and not langs.get().strip(): raise ValueError('Δώσε κωδικούς γλωσσών.')
            if quality.get()=='MP3' and mode.get()=='SRT και ενσωμάτωση': raise ValueError('Η ενσωμάτωση υποτίτλων απαιτεί βίντεο.')
            save(); run(download_args(u,folder.get(),quality.get(),langs.get().strip(),source.get(),mode.get(),filename.get()),kind)
        except (ValueError,OSError) as e: messagebox.showerror('Σφάλμα',str(e))
    def stop():
        nonlocal cancelled
        if p and p.poll() is None:
            cancelled=True
            try:
                if WIN: subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                else: os.killpg(p.pid,signal.SIGTERM)
            except OSError: pass
    buttons=[]
    for name,kind,hint in [('Ανάλυση URL','inspect','Εμφανίζει τίτλο, διάρκεια, διαθέσιμες ποιότητες και υπότιτλους χωρίς λήψη. Σε σφάλμα εξαγωγής δοκιμάζει εναλλακτική πηγή.'),('Λήψη','download','Ξεκινά λήψη σύμφωνα με τις επιλογές σου. Σε σφάλμα εξαγωγής προσπαθεί να βρει εναλλακτική πηγή.'),('Ενημέρωση εργαλείων','update','Ελέγχει και αποκαθιστά το pip αν χρειάζεται, έπειτα ενημερώνει yt-dlp, Deno και curl-cffi. Παρέχει συνοπτική και αναλυτική αναφορά.')]:
        b=help_button(controls,name,lambda k=kind:action(k),hint); b.pack(side='left',padx=3); buttons.append(b)
    stop_btn=help_button(controls,'Ακύρωση',stop,'Διακόπτει την εργασία που εκτελείται.',state='disabled'); stop_btn.pack(side='left',padx=3)
    help_button(controls,'Άνοιγμα φακέλου',open_folder,'Ανοίγει τον φάκελο αποθήκευσης στον διαχειριστή αρχείων.').pack(side='left',padx=3)
    bottom=ttk.Frame(f); bottom.grid(row=13,column=0,columnspan=2,sticky='w',pady=4)
    help_button(bottom,'Αναζήτηση υποτίτλων',lambda:subtitle_tools.show(root,folder.get,next(iter(re.findall(r'Τίτλος: (.*?) \| Διάρκεια:',log.get('1.0','end'))),''),last_video),'Ανοίγει το παράθυρο αναζήτησης σε εξωτερικές πηγές και επεξεργασίας SRT/ZIP.').pack(side='left',padx=3)
    def diagnostic():
        rows=[]
        for name in ('pip','yt-dlp','deno','curl-cffi','yt-dlp-ejs'):
            try: rows.append(name+': '+importlib.metadata.version(name))
            except importlib.metadata.PackageNotFoundError: rows.append(name+': δεν έχει εγκατασταθεί')
        rows.append('FFmpeg: '+str(shutil.which('ffmpeg') or 'δεν βρέθηκε'))
        rows.append('Deno: '+str(DENO if DENO.is_file() else shutil.which('deno') or 'δεν βρέθηκε'))
        messagebox.showinfo('Έλεγχος εργαλείων','\n'.join(rows),parent=root)
    help_button(bottom,'Έλεγχος εργαλείων',diagnostic,'Εμφανίζει εκδόσεις και διαδρομές εγκατεστημένων εργαλείων.').pack(side='left',padx=3)
    def poll():
        nonlocal p,job,last_video,pending_video,last_srt,update_summary
        for _ in range(150):
            try: kind,v=events.get_nowait()
            except queue.Empty: break
            if kind=='available_updates':
                show_update_notices(v); continue
            if kind=='line':
                if v.startswith('SKI_CONFIRM_GENERIC:') and job in ('download','inspect'):
                    try:
                        candidate=json.loads(v.split(':',1)[1]); approved=not cancelled and messagebox.askyesno('Εναλλακτική λήψη',f"Ο γενικός extractor εντόπισε ένα πιθανό βίντεο.\n\nΤίτλος: {candidate['title']}\nΔιάρκεια: {candidate['duration']}\n\nΜπορεί να είναι άλλο βίντεο ή διαφήμιση. Να γίνει λήψη;",parent=root)
                        if p and p.stdin: p.stdin.write('yes\n' if approved else 'no\n'); p.stdin.flush()
                    except (OSError,ValueError,KeyError,tk.TclError): stop()
                    continue
                if v.startswith('↻'): status.set(v.strip())
                if job=='update' and v.startswith('SKI_UPDATE_DETAIL:'):
                    update_details.append(v[len('SKI_UPDATE_DETAIL:'):]); continue
                if job=='update' and v.startswith(('1/2','2/2')):
                    progress.set(10 if v.startswith('1/2') else 50); status.set(v.strip())
                if v.startswith('SKI_FINAL_FILE:'): pending_video=v.split(':',1)[1].strip()
                log.config(state='normal'); log.insert('end',v); log.config(state='disabled'); log.see('end'); m=re.search(r'\[download\]\s+(\d+(?:\.\d+)?)%',v)
                if m: progress.set(min(100,float(m[1]))); status.set(v.strip())
                if 'HTTP Error 429' in v: log.config(state='normal'); log.insert('end','Η υπηρεσία περιορίζει προσωρινά τα αιτήματα. Δοκιμάστε αργότερα ή επιλέξτε υπότιτλους στην πρωτότυπη γλώσσα.\n'); log.config(state='disabled')
            else:
                status.set('Ακυρώθηκε' if cancelled else ('Ολοκληρώθηκε — έλεγξε την αναφορά για προειδοποιήσεις.' if v==0 else f'Απέτυχε ({v}) — δες την αναφορά.'))
                if v==0 and not cancelled:
                    progress.set(100)
                    if job=='download' and Path(pending_video).is_file() and Path(pending_video).suffix.lower()=='.srt': last_srt=pending_video
                    if job=='download' and Path(pending_video).is_file() and Path(pending_video).suffix.lower() in ('.mp4','.mkv','.webm','.avi','.mov','.m4v'): last_video=pending_video
                if job=='update':
                    if cancelled:
                        log.config(state='normal'); log.insert('end','\nΗ ενημέρωση ακυρώθηκε.\n'); log.config(state='disabled')
                    update_summary=log.get('1.0','end-1c')
                    if update_details:
                        details_btn.grid()
                        if v!=0 and not cancelled: toggle_update_details()
                    if v==0 and not cancelled: status.set('Ο έλεγχος και η ενημέρωση ολοκληρώθηκαν.')
                    current=installed_ytdlp()
                    if noticed_ytdlp and version_key(current) is not None and not newer_version(noticed_ytdlp,current):
                        update_notices['yt-dlp'].pack_forget()
                if p and p.stdin:
                    try: p.stdin.close()
                    except OSError: pass
                p=None; job=None
                for b in buttons: b.config(state='normal')
                if notice_update_button is not None: notice_update_button.config(state='normal')
                stop_btn.config(state='disabled')
        root.after(100,poll)
    def close():
        if p and not messagebox.askyesno('Έξοδος','Να διακοπεί η εργασία;'): return
        stop(); save(); root.destroy()
    root.protocol('WM_DELETE_WINDOW',close); root.after(100,poll); root.after(400,start_update_check); root.mainloop()
if __name__=='__main__':
    if sys.argv[1:]==['--update-tools-worker']: sys.exit(update_tools())
    if len(sys.argv)>3 and sys.argv[1]=='--media-worker' and sys.argv[2] in ('inspect','download'):
        sys.exit(run_media_fallback(sys.argv[2],sys.argv[3:]))
    main()
