import os, sys, re, json, shutil, signal, subprocess, threading, queue, tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from urllib.parse import urlsplit
WIN=os.name=='nt'
BASE=Path(__file__).resolve().parent
CONFIG=Path.home()/'.ski-cinetools-video.json'
YTDLP=[sys.executable,'-m','yt_dlp']
# Windows and Linux both use a dedicated Python environment.
def download_args(u, folder, quality, langs, source, mode):
    a=['--ignore-config','--no-playlist','--newline','--progress','--windows-filenames','-P',folder]
    if quality=='MP3': a+=['-x','--audio-format','mp3']
    else:
        h=re.match(r'(\d+)p',quality); fmt=f'bv*[height<={h[1]}]+ba/b[height<={h[1]}]' if h else 'bv*+ba/b'
        a+=['-f',fmt,'--merge-output-format','mp4','--remux-video','mp4']
    if mode!='Χωρίς υπότιτλους':
        if source in ('Αυθεντικοί','Και οι δύο'): a+=['--write-subs']
        if source in ('Αυτόματοι','Και οι δύο'): a+=['--write-auto-subs']
        a+=['--sub-langs',langs,'--sub-format','srt/vtt/best','--convert-subs','srt']
        if mode=='Μόνο SRT': a+=['--skip-download']
        if mode=='SRT και ενσωμάτωση': a+=['--embed-subs']
    return YTDLP+a+['--',u]

def main():
    root=tk.Tk(); root.title('SKI CineTools – Video Downloader v1.4'); root.geometry('810x650'); root.minsize(680,570)
    icon=tk.PhotoImage(file=str(BASE/'ski.png')); root.iconphoto(True,icon)
    f=ttk.Frame(root,padding=15); f.pack(fill='both',expand=True); f.columnconfigure(1,weight=1); f.rowconfigure(9,weight=1)
    default=Path.home()/'Downloads'
    if not WIN and sys.platform != 'darwin':
        try: default=Path(subprocess.check_output(['xdg-user-dir','DOWNLOAD'],text=True).strip())
        except (OSError,subprocess.CalledProcessError): pass
    try: settings=json.loads(CONFIG.read_text(encoding='utf-8'))
    except (OSError,ValueError): settings={}
    url=tk.StringVar(); folder=tk.StringVar(value=settings.get('folder',str(default))); quality=tk.StringVar(value='Βέλτιστη (MP4)'); langs=tk.StringVar(value='el,en'); source=tk.StringVar(value='Αυθεντικοί'); mode=tk.StringVar(value='Χωρίς υπότιτλους'); status=tk.StringVar(value='Έτοιμο'); progress=tk.DoubleVar(); events=queue.Queue(); p=None; job=None; cancelled=False
    def save():
        try: CONFIG.write_text(json.dumps({'folder':folder.get()},ensure_ascii=False),encoding='utf-8')
        except OSError: pass
    def paste():
        try: url.set(root.clipboard_get().strip())
        except tk.TclError: pass
    def browse():
        v=filedialog.askdirectory(initialdir=folder.get());
        if v: folder.set(v); save()
    def open_folder():
        try:
            if WIN: os.startfile(folder.get())
            elif sys.platform == 'darwin': subprocess.Popen(['open',folder.get()])
            else: subprocess.Popen(['xdg-open',folder.get()])
        except OSError as e: messagebox.showerror('Σφάλμα',str(e))
    def field(row,label,var,values=None):
        ttk.Label(f,text=label).grid(row=row,column=0,sticky='w',pady=5)
        w=ttk.Combobox(f,textvariable=var,values=values,state='readonly') if values else ttk.Entry(f,textvariable=var)
        w.grid(row=row,column=1,sticky='ew',padx=8,pady=5); return w
    field(0,'URL',url); ttk.Button(f,text='Επικόλληση',command=paste).grid(row=0,column=2)
    field(1,'Φάκελος',folder); ttk.Button(f,text='Επιλογή…',command=browse).grid(row=1,column=2)
    field(2,'Ποιότητα',quality,['Βέλτιστη (MP4)','1080p (MP4)','720p (MP4)','480p (MP4)','MP3'])
    field(3,'Υπότιτλοι',mode,['Χωρίς υπότιτλους','SRT μαζί με βίντεο','SRT και ενσωμάτωση','Μόνο SRT'])
    field(4,'Προέλευση',source,['Αυθεντικοί','Αυτόματοι','Και οι δύο'])
    field(5,'Γλώσσες (π.χ. el,en)',langs)
    info=ttk.Label(f,text='Ανάλυση URL: εμφανίζει τίτλο, διάρκεια, αναλύσεις και γλώσσες.',wraplength=730); info.grid(row=6,column=0,columnspan=3,sticky='w',pady=5)
    controls=ttk.Frame(f); controls.grid(row=7,column=0,columnspan=3,sticky='ew',pady=8)
    ttk.Progressbar(f,variable=progress,maximum=100).grid(row=8,column=0,columnspan=3,sticky='ew')
    log=tk.Text(f,height=12,wrap='word'); log.grid(row=9,column=0,columnspan=3,sticky='nsew',pady=8)
    ttk.Label(f,textvariable=status,wraplength=730).grid(row=10,column=0,columnspan=3,sticky='w')
    ttk.Label(f,text='Ανεξάρτητη φοιτητική πρωτοβουλία • Λήψη μόνο με σχετικό δικαίωμα.').grid(row=11,column=0,columnspan=3,sticky='w')
    def valid_url():
        u=url.get().strip(); v=urlsplit(u)
        if v.scheme not in ('http','https') or not v.hostname: raise ValueError('Δώσε έγκυρο URL HTTP/HTTPS.')
        return u
    def run(args,kind):
        nonlocal p,job,cancelled
        if p is not None: return
        opts={'creationflags':subprocess.CREATE_NO_WINDOW} if WIN else {'start_new_session':True}
        p=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',env={**os.environ,'PYTHONIOENCODING':'utf-8'},**opts)
        job=kind; cancelled=False; progress.set(0); log.delete('1.0','end'); status.set('Εκτέλεση…')
        for b in buttons: b.config(state='disabled')
        stop_btn.config(state='normal')
        def worker(proc):
            for line in proc.stdout: events.put(('line',line))
            events.put(('done',proc.wait()))
        threading.Thread(target=worker,args=(p,),daemon=True).start()
    def action(kind):
        try:
            if kind=='update':
                if messagebox.askyesno('Ενημέρωση','Ενημέρωση yt-dlp μέσω pip;'): run([sys.executable,'-m','pip','install','--upgrade','yt-dlp[default]'],'update')
                return
            u=valid_url()
            if kind=='inspect': run(YTDLP+['--ignore-config','--no-playlist','--skip-download','--print','Τίτλος: %(title)s | Διάρκεια: %(duration_string)s','--list-formats','--list-subs','--',u],kind); return
            if not Path(folder.get()).is_dir(): raise ValueError('Επίλεξε υπάρχοντα φάκελο.')
            if mode.get()!='Χωρίς υπότιτλους' and not langs.get().strip(): raise ValueError('Δώσε κωδικούς γλωσσών.')
            if quality.get()=='MP3' and mode.get()=='SRT και ενσωμάτωση': raise ValueError('Η ενσωμάτωση υποτίτλων απαιτεί βίντεο.')
            save(); run(download_args(u,folder.get(),quality.get(),langs.get().strip(),source.get(),mode.get()),kind)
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
    for name,kind in [('Ανάλυση URL','inspect'),('Λήψη','download'),('Ενημέρωση yt-dlp','update')]:
        b=ttk.Button(controls,text=name,command=lambda k=kind:action(k)); b.pack(side='left',padx=3); buttons.append(b)
    stop_btn=ttk.Button(controls,text='Ακύρωση',command=stop,state='disabled'); stop_btn.pack(side='left',padx=3)
    ttk.Button(controls,text='Άνοιγμα φακέλου',command=open_folder).pack(side='left',padx=3)
    def poll():
        nonlocal p,job
        for _ in range(150):
            try: kind,v=events.get_nowait()
            except queue.Empty: break
            if kind=='line':
                log.insert('end',v); log.see('end'); m=re.search(r'\[download\]\s+(\d+(?:\.\d+)?)%',v)
                if m: progress.set(min(100,float(m[1]))); status.set(v.strip())
            else:
                status.set('Ακυρώθηκε' if cancelled else ('Ολοκληρώθηκε — έλεγξε την αναφορά για προειδοποιήσεις.' if v==0 else f'Απέτυχε ({v}) — δες την αναφορά.'))
                if v==0 and not cancelled: progress.set(100)
                p=None; job=None
                for b in buttons: b.config(state='normal')
                stop_btn.config(state='disabled')
        root.after(100,poll)
    def close():
        if p and not messagebox.askyesno('Έξοδος','Να διακοπεί η εργασία;'): return
        stop(); save(); root.destroy()
    root.protocol('WM_DELETE_WINDOW',close); root.after(100,poll); root.mainloop()
if __name__=='__main__': main()
