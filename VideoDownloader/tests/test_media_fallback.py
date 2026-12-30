"""Offline regression tests; never download real media or contact a website.
Run from the repository root: python3 -m unittest discover -s VideoDownloader/tests -v
"""
import contextlib
import html
import importlib.util
import io
import json
import os
import tempfile
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

SRC=Path(__file__).resolve().parents[1]/'src'
sys.path.insert(0,str(SRC))
spec=importlib.util.spec_from_file_location('ski_downloader',SRC/'ski-video-downloader.py')
app=importlib.util.module_from_spec(spec); spec.loader.exec_module(app)

ARTICLE='https://www.megatv.com/2026/09/15/dypa-erotimata-gia-to-ktirio-pou-stoixise-36-ekatommyria-eyro'
EMBED='https://www.megatv.com/embed/?p=20202498239'
PAGE='https://news.example.org/article'
STREAM='https://cdn.example.org/content/playlist.m3u8?token=sample'
FRAME=f'<iframe src="{EMBED}" allow="autoplay; picture-in-picture"></iframe>'
GOOD=app.AttemptResult(0,[])
EXTRACT=app.AttemptResult(1,['ERROR: [megatvcom] Unable to extract article id; please report this issue'])

class Discovery(unittest.TestCase):
    def test_mega_frame(self):
        self.assertEqual(app.discover_media(FRAME,ARTICLE),[(False,[EMBED])])
    def test_mega_copyable_markup(self):
        for markup in (f'<textarea>{html.escape(FRAME)}</textarea>',f'<div>{html.escape(FRAME)}</div>',f'<input value="{html.escape(FRAME,quote=True)}">'):
            with self.subTest(markup=markup):
                self.assertEqual(app.discover_media(markup,ARTICLE),[(False,[EMBED])])
    def test_relative_lazy_frame(self):
        self.assertEqual(app.discover_media('<iframe data-src="/embed/?p=123&amp;x=1"></iframe>',PAGE),[(False,['https://news.example.org/embed/?p=123&x=1'])])
    def test_metadata_precedence_and_dedup(self):
        doc=f'<meta property="og:video" content="{EMBED}"><meta property="og:video:secure_url" content="{EMBED}"><iframe src="https://other.example.org/embed/abc"></iframe>{FRAME}'
        self.assertEqual(app.discover_media(doc,ARTICLE),[(False,[EMBED])])
    def test_https_preferred(self):
        doc='<meta property="og:video" content="http://news.example.org/embed/1"><meta property="og:video:secure_url" content="https://news.example.org/embed/1">'
        self.assertEqual(app.discover_media(doc,PAGE),[(False,['https://news.example.org/embed/1'])])
    def test_jsonld_embed_and_hls(self):
        data={'@graph':[{'@type':'Article','url':PAGE},{'@type':['VideoObject'],'embedUrl':EMBED,'contentUrl':STREAM}]}
        doc='<script type="application/ld+json">'+json.dumps(data)+'</script>'
        self.assertEqual(app.discover_media(doc,PAGE),[(False,[EMBED]),(True,[STREAM])])
    def test_video_hls_mpd_mp4_and_ad_filter(self):
        for ext in ('m3u8','mpd','mp4'):
            with self.subTest(ext=ext):
                url='https://cdn.example.org/movie.'+ext+'?v=1&x=2'
                doc=f'<iframe src="https://ads.example.org/embed/3"></iframe><video src="{html.escape(url)}"><source src="https://cdn.example.org/preroll.mp4"></video>'
                self.assertEqual(app.discover_media(doc,PAGE),[(True,[url])])
    def test_ignores_non_video_markup_and_unsafe_urls(self):
        doc='<a href="https://cdn.example.org/file.mp4">link</a><script>var ad="https://ads.example.org/file.mp4"</script><iframe src="javascript:alert(1)" allowfullscreen></iframe><iframe src="http://127.0.0.1/embed/1"></iframe><iframe src="http://localhost/embed/1"></iframe><iframe src="https://user:pw@example.org/embed/1"></iframe><picture><source src="image.webp"></picture>'
        self.assertEqual(app.discover_media(doc,PAGE),[])
    def test_ambiguous_frames(self):
        doc='<iframe src="/embed/first"></iframe><iframe src="/embed/second"></iframe>'
        self.assertEqual(len(app.discover_media(doc,PAGE)[0][1]),2)


class PlayerScriptDiscovery(unittest.TestCase):
    def test_kwik_player_declared_stream(self):
        doc=f'<div id="player_div_id" data-kwik_image="https://news.example.org/photo.png" data-kwik_source="{STREAM}" data-kwik_label="News"></div><script>const kwSource = elKw.dataset.kwik_source; const Preroll = "https://pubads.g.doubleclick.net/gampad/ads"; const p={{sources:[{{src:kwSource,type:"application/x-mpegURL"}}]}};</script>'
        self.assertEqual(app.discover_media(doc,EMBED),[(True,[STREAM])])
    def test_kwik_hyphen_variant(self):
        self.assertEqual(app.discover_media(f'<div data-kwik-source="{STREAM}"></div>',EMBED),[(True,[STREAM])])
    def test_kwik_primary_beats_unlabelled_script(self):
        doc=f'<div data-kwik_source="{STREAM}"></div><script>play("https://cdn.example.org/other.mp4");</script>'
        self.assertEqual(app.discover_media(doc,EMBED),[(True,[STREAM])])
    def test_jwplayer_inline_file(self):
        doc=f'<script>jwplayer("player").setup({{file: "{STREAM}"}});</script>'
        self.assertEqual(app.discover_media(doc,EMBED),[(True,[STREAM])])
    def test_unlabelled_only_player_page(self):
        doc=f'<script>myPlayer.play("{STREAM}");</script>'
        self.assertEqual(app.discover_media(doc,EMBED),[(True,[STREAM])])
        self.assertEqual(app.discover_media(doc,PAGE),[])
    def test_escaped_json_url(self):
        escaped=STREAM.replace('/',r'\/').replace('=',r'\u003d')
        doc=f'<script>const config={{"file":"{escaped}"}};</script>'
        self.assertEqual(app.discover_media(doc,EMBED),[(True,[STREAM])])
    def test_script_ad_filter(self):
        doc=f'<script>const adUrl="https://cdn.example.org/file.mp4"; const p={{file:"{STREAM}", preroll:"https://cdn.example.org/preroll.mp4"}};</script>'
        self.assertEqual(app.discover_media(doc,EMBED),[(True,[STREAM])])
    def test_script_ambiguous(self):
        doc=f'<script>const p={{file:"{STREAM}", videoUrl:"https://cdn.example.org/other.mp4"}};</script>'
        self.assertEqual(len(app.discover_media(doc,EMBED)[0][1]),2)
    def test_config_data_attribute(self):
        doc='<div data-player-config="'+html.escape(json.dumps({"sources":[{"file":STREAM}]}),quote=True)+'"></div>'
        self.assertEqual(app.discover_media(doc,PAGE),[(True,[STREAM])])
    def test_relative_typed_source(self):
        self.assertEqual(app.discover_media('<script>var streamUrl="/vod/video.mpd";</script>',PAGE),[(True,['https://news.example.org/vod/video.mpd'])])
    def test_no_external_script_or_network(self):
        self.assertEqual(app.discover_media('<script src="https://example.org/player.js"></script>',EMBED),[])


class Classification(unittest.TestCase):
    def test_extraction(self): self.assertTrue(EXTRACT.retryable)
    def test_unsupported(self): self.assertTrue(app.AttemptResult(1,['ERROR: Unsupported URL: '+PAGE]).retryable)
    def test_success(self): self.assertFalse(app.AttemptResult(0,EXTRACT.lines).retryable)
    def test_access_and_network_failures(self):
        for reason in ('HTTP Error 403','HTTP Error 429','DRM protected','login required','age restricted','geo-restricted','certificate verify failed','connection timed out','HTTP Error 451'):
            with self.subTest(reason=reason):
                self.assertFalse(app.AttemptResult(1,['ERROR: Unable to extract video: '+reason]).retryable)
        self.assertFalse(app.AttemptResult(1,['WARNING: This video is DRM protected',*EXTRACT.lines]).retryable)
    def test_no_retry_after_transfer(self):
        for line in ('[download] Destination: file.mp4','[info] Writing video subtitles to: file.srt','[Merger] Merging formats','SKI_FINAL_FILE:/tmp/file.mp4'):
            self.assertFalse(app.AttemptResult(1,[line,*EXTRACT.lines]).retryable)
    def test_format_failure(self): self.assertFalse(app.AttemptResult(1,['ERROR: Requested format is not available']).retryable)

class Flow(unittest.TestCase):
    def flow(self,url=ARTICLE,kind='download',results=(EXTRACT,GOOD),pages=None,info=None,approve=True):
        opts=['--ignore-config','--no-playlist','-P','/folder with space','-o','named.%(ext)s','--write-subs','--sub-langs','el,en']
        run=Mock(side_effect=results); fetch=Mock(side_effect=lambda u,referer=None:((pages or {}).get(u,''),u)); probe=Mock(return_value=info); confirm=Mock(return_value=approve); log=Mock()
        code=app.run_media_fallback(kind,opts+['--',url],run,fetch,probe,confirm,log)
        return code,run,fetch,probe,confirm,log,opts
    def test_normal_success_no_extra_network(self):
        code,run,fetch,probe,*_=self.flow(results=(GOOD,))
        self.assertEqual(code,0); run.assert_called_once(); fetch.assert_not_called(); probe.assert_not_called()
    def test_mega_automatic_embed_preserves_options(self):
        code,run,fetch,probe,confirm,log,opts=self.flow(pages={ARTICLE:f'<textarea>{html.escape(FRAME)}</textarea>'})
        self.assertEqual(code,0); self.assertEqual(run.call_args.args[0],opts+['--playlist-items','1','--add-headers','Referer:'+ARTICLE,'--',EMBED]); probe.assert_not_called(); confirm.assert_not_called()
    def test_inspect_uses_same_fallback(self):
        code,run,*_=self.flow(kind='inspect',pages={ARTICLE:FRAME}); self.assertEqual(code,0); self.assertEqual(run.call_args.args[0][-1],EMBED)
    def test_embed_fails_then_direct(self):
        code,run,fetch,probe,confirm,log,opts=self.flow(results=(EXTRACT,EXTRACT,GOOD),pages={ARTICLE:FRAME,EMBED:f'<video src="{STREAM}"></video>'})
        self.assertEqual(code,0); self.assertEqual(run.call_args.args[0][-1],STREAM); self.assertEqual(fetch.call_count,2); probe.assert_not_called()
        self.assertIn('Referer:https://www.megatv.com/embed/',run.call_args.args[0])
    def test_direct_on_original_page(self):
        code,run,*_=self.flow(pages={ARTICLE:f'<video src="{STREAM}"></video>'}); self.assertEqual(code,0); self.assertEqual(run.call_args.args[0][-1],STREAM)
    def test_direct_input_not_retried(self):
        code,run,fetch,probe,*_=self.flow(url=STREAM,results=(EXTRACT,)); self.assertEqual(code,1); fetch.assert_not_called(); probe.assert_not_called()
    def test_access_failure_not_retried(self):
        code,run,fetch,probe,*_=self.flow(results=(app.AttemptResult(1,['ERROR: HTTP Error 403: Unable to extract video']),)); self.assertEqual(code,1); fetch.assert_not_called(); probe.assert_not_called()
    def test_no_fallback_after_started(self):
        code,run,fetch,probe,*_=self.flow(results=(app.AttemptResult(1,['[download] Destination: video.mp4',*EXTRACT.lines]),)); self.assertEqual(code,1); fetch.assert_not_called(); probe.assert_not_called()
    def test_ambiguous_halts(self):
        code,run,fetch,probe,confirm,log,opts=self.flow(results=(EXTRACT,),pages={ARTICLE:FRAME+'<iframe src="/embed/?p=2"></iframe>'}); self.assertEqual(code,1); run.assert_called_once(); probe.assert_not_called(); self.assertTrue(any(EMBED in c.args[0] for c in log.call_args_list))
    def test_generic_confirmation(self):
        info={'title':'possible video','duration':'1:44'}
        code,run,fetch,probe,confirm,log,opts=self.flow(info=info)
        self.assertEqual(code,0); confirm.assert_called_once_with(info); self.assertEqual(run.call_args.args[0],opts+app.GENERIC_OPTIONS+['--playlist-items','1','--',ARTICLE])
    def test_generic_decline(self):
        code,run,fetch,probe,confirm,*_=self.flow(results=(EXTRACT,),info={'title':'possible video','duration':'1:44'},approve=False)
        self.assertEqual(code,1); run.assert_called_once(); confirm.assert_called_once()
    def test_inspect_generic_no_confirmation(self):
        code,run,fetch,probe,confirm,*_=self.flow(kind='inspect',info={'title':'possible video','duration':'1:44'})
        self.assertEqual(code,0); confirm.assert_not_called()
    def test_generic_no_result(self):
        code,run,fetch,probe,confirm,*_=self.flow(results=(EXTRACT,)); self.assertEqual(code,1); run.assert_called_once(); probe.assert_called_once(); confirm.assert_not_called()


    def test_megatv_kwik_player_flow(self):
        doc=f'<div id="player_div_id" data-kwik_source="{STREAM}"></div><script>const kwSource = elKw.dataset.kwik_source;</script>'
        code,run,fetch,probe,confirm,log,opts=self.flow(results=(EXTRACT,EXTRACT,GOOD),pages={ARTICLE:FRAME,EMBED:doc})
        self.assertEqual(code,0); self.assertEqual(run.call_args.args[0][-1],STREAM); probe.assert_not_called()
    def test_megatv_log_then_inline_hls(self):
        # Both specific extractor calls fail exactly as in the real report.
        doc=f'<script>myPlayer.setup({{file: "{STREAM}"}});</script>'
        code,run,fetch,probe,confirm,log,opts=self.flow(results=(EXTRACT,EXTRACT,GOOD),pages={ARTICLE:FRAME,EMBED:doc})
        self.assertEqual(code,0); self.assertEqual(run.call_args.args[0][-1],STREAM)
        self.assertIn('Referer:https://www.megatv.com/embed/',run.call_args.args[0]); fetch.assert_any_call(EMBED,ARTICLE); probe.assert_not_called()
    def test_generic_on_embed_before_article(self):
        info={'title':'possible video','duration':'1:44'}
        code,run,fetch,probe,confirm,log,opts=self.flow(results=(EXTRACT,EXTRACT,GOOD),pages={ARTICLE:FRAME},info=info)
        self.assertEqual(code,0); probe.assert_called_once_with(EMBED,ARTICLE)
        self.assertEqual(run.call_args.args[0][-1],EMBED); self.assertIn('Referer:'+ARTICLE,run.call_args.args[0]); confirm.assert_called_once_with(info)
    def test_generic_checks_both_embed_and_article(self):
        code,run,fetch,probe,confirm,log,opts=self.flow(results=(EXTRACT,EXTRACT),pages={ARTICLE:FRAME})
        self.assertEqual(code,1); self.assertEqual([x.args for x in probe.call_args_list],[(EMBED,ARTICLE),(ARTICLE,None)])
    def test_no_generic_retries_after_access_error(self):
        run=Mock(side_effect=(EXTRACT,EXTRACT)); fetch=Mock(side_effect=lambda u,r=None:((FRAME if u==ARTICLE else ''),u)); probe=Mock(side_effect=app.MediaAccessError('restricted'))
        code=app.run_media_fallback('download',['--',ARTICLE],run,fetch,probe,Mock(),Mock())
        self.assertEqual(code,1); probe.assert_called_once_with(EMBED,ARTICLE)


class GenericProbe(unittest.TestCase):
    def mock_probe(self,data,stderr='',code=0):
        completed=subprocess.CompletedProcess([],code,json.dumps(data),stderr)
        with patch.object(app.subprocess,'run',return_value=completed) as run, contextlib.redirect_stdout(io.StringIO()):
            info=app.generic_probe(PAGE)
            self.assertIn('--simulate',run.call_args.args[0]); self.assertIn('--dump-single-json',run.call_args.args[0]); self.assertIn('--yes-playlist',run.call_args.args[0]); return info
    def test_single(self):
        self.assertEqual(self.mock_probe({'title':'test','duration_string':'1:44','formats':[{'url':STREAM}]}),{'title':'test','duration':'1:44'})
    def test_multiple(self):
        self.assertIsNone(self.mock_probe({'_type':'playlist','entries':[{'url':STREAM},{'url':EMBED}]}))
    def test_drm(self):
        with self.assertRaises(app.MediaAccessError): self.mock_probe({'title':'test','formats':[{'url':STREAM,'has_drm':True}]})
    def test_access(self):
        with self.assertRaises(app.MediaAccessError): self.mock_probe({'title':'test','url':STREAM},stderr='WARNING: HTTP Error 403')
    def test_no_formats(self): self.assertIsNone(self.mock_probe({'title':'test'}))

class ExistingOptions(unittest.TestCase):
    def test_mp3_and_srt_settings(self):
        a=app.download_args(PAGE,'/tmp','MP3','el,en','Και οι δύο','SRT μαζί με βίντεο','My report')
        self.assertIn('--audio-format',a); self.assertIn('mp3',a); self.assertIn('--write-subs',a); self.assertIn('--write-auto-subs',a); self.assertIn('el,en',a); self.assertIn('My report [%(id).40B].%(ext)s',a)
    def test_quality_and_embedded_subtitles(self):
        a=app.download_args(PAGE,'/tmp','720p (MP4)','el','Αυθεντικοί','SRT και ενσωμάτωση')
        self.assertIn('bv*[height<=720]+ba/b[height<=720]',a); self.assertIn('--embed-subs',a); self.assertIn('--remux-video',a)
    def test_updates_version_parser(self):
        parser=app.PublishedVersionParser(); parser.feed('<span class="version">Video Downloader v1.6.5</span>'); self.assertEqual(parser.version,'1.6.5'); self.assertTrue(app.newer_version('1.6.5','1.6.4')); self.assertEqual(app.APP_VERSION,'1.6.5')

class WorkerIntegration(unittest.TestCase):
    def run_worker(self,child,kind,url):
        # Exercise the actual subprocess boundary with a fake yt-dlp package.
        with tempfile.TemporaryDirectory() as root:
            fake=Path(root)/'yt_dlp'; fake.mkdir(); (fake/'__init__.py').touch()
            (fake/'__main__.py').write_text(child,encoding='utf-8')
            env={**os.environ,'PYTHONPATH':root,'PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1'}
            cmd=[sys.executable,'-u',str(SRC/'ski-video-downloader.py'),'--media-worker',kind,'--ignore-config','--no-playlist','--',url]
            return subprocess.run(cmd,capture_output=True,encoding='utf-8',env=env,timeout=10)
    def test_worker_streams_download_markers(self):
        result=self.run_worker('print("[download] 100%")\nprint("SKI_FINAL_FILE:/tmp/safe.mp4")','download',STREAM)
        self.assertEqual(result.returncode,0,result.stderr); self.assertIn('[download] 100%',result.stdout); self.assertIn('SKI_FINAL_FILE:/tmp/safe.mp4',result.stdout)
    def test_worker_keeps_error_status(self):
        result=self.run_worker('import sys\nprint("ERROR: [generic] Unable to extract video",file=sys.stderr)\nsys.exit(1)','inspect',STREAM)
        self.assertEqual(result.returncode,1,result.stderr); self.assertIn('Unable to extract video',result.stdout); self.assertNotIn('Αναζήτηση εναλλακτικού',result.stdout)

if __name__=='__main__': unittest.main()
