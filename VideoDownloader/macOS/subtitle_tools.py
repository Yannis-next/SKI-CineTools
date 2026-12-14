import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, font
import native_dialogs as filedialog
import json, re, webbrowser, urllib.request, urllib.parse, threading, queue, io, zipfile, struct, os
from pathlib import Path
DEFAULT=[{'name':n,'url':u,'search_url':q,'enabled':True} for n,u,q in [
 ('Greek-Subtitles (GR)','https://gr.greek-subtitles.com/','https://gr.greek-subtitles.com/search.php?name={title}'),
 ('Greek-Subtitles (WWW)','https://www.greek-subtitles.com/','https://www.greek-subtitles.com/search.php?name={title}'),
 ('GreekSubs','https://greeksubs.net/','https://greeksubs.net/search/{title}'),
 ('OpenSubtitles','https://www.opensubtitles.com/','https://www.opensubtitles.com/el/el/search-all/q-{title}/hearing_impaired-include/machine_translated-/trusted_sources-'),('SubDL','https://subdl.com/','https://subdl.com/search/{title}')]]
OLD_HOSTS={'opensubtitles.com','subdl.com','greeksubs.net','greeksubtitles.info','subs4free.com','subtitles.gr'}
def defaults(): return [dict(x) for x in DEFAULT]
def host(u): return (urllib.parse.urlsplit(u).hostname or '').removeprefix('www.')
def search_url(source,title='',year='',lang='',imdb=''):
 template=source.get('search_url') or source['url']
 values={'title':title,'year':year,'lang':lang,'imdb':imdb,'query':' '.join(x for x in (title,year,lang) if x)}
 return valid_url(re.sub(r'\{(title|year|lang|imdb|query)\}',lambda m:urllib.parse.quote(values[m[1]],safe=''),template))
CFG=Path.home()/'.ski-cinetools-subtitles.json'
def valid_url(u):
 p=urllib.parse.urlsplit(u)
 if p.scheme not in ('http','https') or not p.hostname or p.username or p.password: raise ValueError('Απαιτείται έγκυρο HTTP/HTTPS URL.')
 return u

def load():
 try: return validate(json.loads(CFG.read_text(encoding='utf-8')))
 except (OSError,ValueError,TypeError): return {'sources':defaults(),'language':'el','schema':3}
def validate(d):
 if not isinstance(d,dict) or not isinstance(d.get('sources'),list): raise ValueError('Μη έγκυρες ρυθμίσεις')
 sources=[]
 for x in d['sources']:
  if not isinstance(x,dict) or 'name' not in x or 'url' not in x: continue
  u=valid_url(str(x['url'])); q=str(x.get('search_url',''))
  if q: valid_url(q)
  sources.append({'name':str(x['name']),'url':u,'search_url':q,'enabled':bool(x.get('enabled',True))})
 if d.get('schema') not in (2,3):
  old=sources; sources=defaults()
  for x in old:
   match=next((v for v in sources if host(v['url'])==host(x['url']) and x['url'].rstrip('/')==v['url'].rstrip('/')),None)
   if match:
    match['enabled']=x['enabled']
    if x['search_url']: match['search_url']=x['search_url']
   elif host(x['url']) not in OLD_HOSTS or urllib.parse.urlsplit(x['url']).path not in ('','/'): sources.append(x)
 if d.get('schema')!=3:
  for x in sources:
   match=next((v for v in DEFAULT if x['url'].rstrip('/')==v['url'].rstrip('/')),None)
   if match and not x['search_url']: x['search_url']=match['search_url']
 return {'language':str(d.get('language','el')),'sources':sources,'schema':3}
def decode(data):
 for enc in ('utf-8-sig','utf-16','cp1253','cp1252') if data.startswith((b'\xff\xfe',b'\xfe\xff')) else ('utf-8-sig','cp1253','cp1252'):
  try: return data.decode(enc)
  except UnicodeError: pass
 raise ValueError('Άγνωστη κωδικοποίηση')
def shift_srt(text, seconds):
 def sub(m):
  h,mi,s,ms=map(int,m.groups()); t=max(0,((h*60+mi)*60+s)*1000+ms+round(seconds*1000)); h,t=divmod(t,3600000); mi,t=divmod(t,60000); s,ms=divmod(t,1000); return f'{h:02}:{mi:02}:{s:02},{ms:03}'
 if not re.search(r'\d+:\d\d:\d\d,\d{3}\s*-->',text): raise ValueError('Δεν είναι έγκυρο SRT.')
 return re.sub(r'(\d+):(\d\d):(\d\d),(\d{3})(?=\s*(?:-->|$|\n|\r))',sub,text,flags=re.M)
def request(url,headers=None,data=None,limit=20*1024*1024):
 with urllib.request.urlopen(urllib.request.Request(valid_url(url),headers=headers or {},data=data),timeout=25) as r:
  out=r.read(limit+1)
 if len(out)>limit: raise ValueError('Το αρχείο υπερβαίνει το όριο 20 MB.')
 return out
def unpack(data):
 if not zipfile.is_zipfile(io.BytesIO(data)): return [('subtitle.srt',data)]
 with zipfile.ZipFile(io.BytesIO(data)) as z:
  files=[x for x in z.infolist() if x.filename.lower().endswith('.srt') and x.file_size<=5*1024*1024]
  if not files or len(files)>100 or sum(x.file_size for x in files)>20*1024*1024: raise ValueError('Δεν βρέθηκε κατάλληλο SRT ή το ZIP είναι υπερβολικά μεγάλο.')
  return [(x.filename,z.read(x)) for x in files]

def tooltip(widget, text):
 """Delayed, non-interactive hint; shared by both windows."""
 timer=None; popup=None
 def hide(event=None):
  nonlocal timer,popup
  if timer is not None:
   try: widget.after_cancel(timer)
   except tk.TclError: pass
   timer=None
  if popup is not None:
   try: popup.destroy()
   except tk.TclError: pass
   popup=None
 def display():
  nonlocal timer,popup
  timer=None
  if not widget.winfo_exists() or not widget.winfo_viewable(): return
  popup=tk.Toplevel(widget); popup.wm_overrideredirect(True)
  try: popup.wm_attributes('-topmost',True)
  except tk.TclError: pass
  tk.Label(popup,text=text,justify='left',wraplength=380,bg='#fff7d6',fg='#202020',relief='solid',borderwidth=1,padx=8,pady=5).pack()
  popup.update_idletasks()
  x=min(widget.winfo_rootx()+8,max(0,widget.winfo_screenwidth()-popup.winfo_reqwidth()-8))
  y=widget.winfo_rooty()+widget.winfo_height()+5
  if y+popup.winfo_reqheight()>widget.winfo_screenheight(): y=max(0,widget.winfo_rooty()-popup.winfo_reqheight()-5)
  popup.wm_geometry(f'+{max(0,x)}+{max(0,y)}')
 def enter(event=None):
  nonlocal timer
  hide(); timer=widget.after(550,display)
 for event,fn in [('<Enter>',enter),('<Leave>',hide),('<ButtonPress>',hide),('<Destroy>',hide),('<Unmap>',hide)]:
  widget.bind(event,fn,add='+')
 return widget

def help_button(parent,text,command,hint,**kw):
 return tooltip(ttk.Button(parent,text=text,command=command,**kw),hint)

WEBSITE='https://yannis-next.github.io/SKI-CineTools/'

def add_footer(parent, row, columns):
 footer=ttk.Frame(parent); footer.grid(row=row,column=0,columnspan=columns,sticky='ew',pady=(6,0))
 ttk.Separator(footer,orient='horizontal').pack(fill='x',pady=(0,6))
 ttk.Label(footer,text='🎬 SKI CineTools – Από φοιτητές, για φοιτητές.',anchor='center').pack(fill='x')
 def open_website():
  try:
   if not webbrowser.open(WEBSITE): raise RuntimeError('Δεν βρέθηκε διαθέσιμος φυλλομετρητής.')
  except Exception as e: messagebox.showerror('Άνοιγμα ιστοσελίδας',str(e)+'\n'+WEBSITE,parent=parent.winfo_toplevel())
 root=parent._root()
 if not hasattr(root,'_ski_link_font'):
  root._ski_link_font=font.nametofont('TkDefaultFont').copy(); root._ski_link_font.configure(underline=True)
 ttk.Style(parent).configure('Website.TButton',font=root._ski_link_font,relief='flat',padding=(4,2))
 link=help_button(footer,'🌐 Ιστοσελίδα • Νέες εκδόσεις • Οδηγίες',open_website,'Επισκέψου την ιστοσελίδα των SKI CineTools για νέες εκδόσεις, οδηγίες και άλλες εφαρμογές.',style='Website.TButton',cursor='hand2')
 link.pack(); link.bind('<Return>',lambda e:link.invoke())
 return footer

def install_shortcuts(root):
 # Direct clipboard operations avoid relying on platform-specific virtual-event mappings.
 system=root.tk.call('tk','windowingsystem')
 modifier='Command' if system=='aqua' else 'Control'
 label='Cmd' if system=='aqua' else 'Ctrl'
 def editable(w):
  if isinstance(w,ttk.Widget): return not (w.instate(['disabled']) or w.instate(['readonly']))
  return str(w.cget('state'))=='normal'
 def selection(w):
  try:
   if isinstance(w,tk.Text): return w.get('sel.first','sel.last')
   return w.get()[int(w.index('sel.first')):int(w.index('sel.last'))]
  except tk.TclError: return ''
 def delete_selection(w):
  if not editable(w) or not selection(w): return
  w.delete('sel.first','sel.last')
 def operate(w,action):
  try:
   if action=='a':
    if isinstance(w,tk.Text): w.tag_add('sel','1.0','end-1c')
    else: w.selection_range(0,'end'); w.icursor('end')
   elif action in ('c','x'):
    if action=='x' and not editable(w): return 'break'
    value=selection(w)
    if value:
     w.clipboard_clear(); w.clipboard_append(value)
     if action=='x': delete_selection(w)
   elif action=='v' and editable(w):
    value=w.clipboard_get()
    if not isinstance(w,tk.Text): value=value.replace('\r','').replace('\n','')
    delete_selection(w); w.insert('insert',value)
   elif action=='delete': delete_selection(w)
  except tk.TclError: pass
  return 'break'
 def fallback(event):
  key=event.keysym.lower()
  action={'greek_alpha':'a','greek_psi':'c','greek_chi':'x','greek_omega':'v'}.get(key)
  if system=='win32' and not action: action={65:'a',67:'c',88:'x',86:'v'}.get(event.keycode)
  if action: return operate(event.widget,action)
 menu=tk.Menu(root,tearoff=False)
 def context(event):
  w=event.widget; w.focus_set()
  menu.delete(0,'end')
  selected=bool(selection(w)); can_edit=editable(w)
  try: w.clipboard_get(); can_paste=True
  except tk.TclError: can_paste=False
  for title,action,enabled,accel in (
      ('Αποκοπή','x',can_edit and selected,label+'+X'),('Αντιγραφή','c',selected,label+'+C'),
      ('Επικόλληση','v',can_edit and can_paste,label+'+V'),('Διαγραφή','delete',can_edit and selected,''),
      ('Επιλογή όλων','a',True,label+'+A')):
   if action=='a': menu.add_separator()
   menu.add_command(label=title,accelerator=accel,state='normal' if enabled else 'disabled',command=lambda a=action:operate(w,a))
  try: menu.tk_popup(event.x_root,event.y_root)
  finally: menu.grab_release()
  return 'break'
 for cls in ('Text','Entry','TEntry','TCombobox','Spinbox','TSpinbox'):
  for mod in (('Control','Command') if system=='aqua' else ('Control',)):
   for action in ('a','c','x','v'):
    for key in (action,action.upper()):
     root.bind_class(cls,f'<{mod}-{key}>',lambda e,a=action:operate(e.widget,a))
   root.bind_class(cls,f'<{mod}-KeyPress>',fallback)
  root.bind_class(cls,'<Shift-Insert>',lambda e:operate(e.widget,'v'))
  root.bind_class(cls,'<Button-3>',context)
  if system=='aqua':
   root.bind_class(cls,'<Button-2>',context)
   root.bind_class(cls,'<Control-Button-1>',context)

def show(root,folder,initial_title='',initial_video=''):
 w=tk.Toplevel(root); w.title('SKI CineTools – Αναζήτηση υποτίτλων'); w.geometry('990x740'); w.minsize(850,660)
 cfg=load(); q=queue.Queue(); busy=False; last_srt=''
 f=ttk.Frame(w,padding=10); f.pack(fill='both',expand=True); f.columnconfigure(1,weight=1); f.rowconfigure(7,weight=1)
 title=tk.StringVar(value=initial_title); year=tk.StringVar(); lang=tk.StringVar(value=cfg['language']); imdb=tk.StringVar(); video=tk.StringVar(value=initial_video); direct=tk.StringVar(); offset=tk.StringVar(value='0'); status=tk.StringVar(value='Έτοιμο • Αναζήτηση στον browser.')
 if initial_video and not title.get(): title.set(Path(initial_video).stem)
 def field(i,label,var,hint):
  lab=ttk.Label(f,text=label); lab.grid(row=i,column=0,sticky='w',padx=(0,8)); tooltip(lab,hint)
  entry=ttk.Entry(f,textvariable=var); entry.grid(row=i,column=1,sticky='ew',pady=3); tooltip(entry,hint)
 for i,(l,v,h) in enumerate([
  ('Τίτλος',title,'Τίτλος της ταινίας ή του βίντεο. Μπορείς να τον διορθώσεις πριν την αναζήτηση.'),
  ('Έτος',year,'Προαιρετικό έτος κυκλοφορίας. Χρησιμοποιείται αν το πρότυπο της πηγής περιέχει {year}.'),
  ('Γλώσσες (el,en)',lang,'Κωδικοί γλώσσας, π.χ. el για ελληνικά. Χρησιμοποιούνται αν το πρότυπο περιέχει {lang}.'),
  ('IMDb ID',imdb,'Προαιρετικό IMDb ID, π.χ. tt1234567. Χρησιμοποιείται αν το πρότυπο περιέχει {imdb}.'),
  ('Τοπικό βίντεο',video,'Προαιρετικό αρχείο βίντεο για πρόταση τίτλου, φακέλου και ονόματος SRT.'),
  ('URL αρχείου SRT/ZIP',direct,'Απευθείας σύνδεσμος αρχείου υποτίτλων, όχι η σελίδα αποτελεσμάτων.'),
  ('Μετατόπιση (δευτ.)',offset,'Θετικός αριθμός: αργότερα. Αρνητικός: νωρίτερα. 0: μόνο μετατροπή σε UTF-8. Δέχεται δεκαδικά.')]): field(i,l,v,h)
 ttk.Label(f,text='(+) αργότερα / (−) νωρίτερα').grid(row=6,column=2,sticky='w',padx=5)
 def choose_video():
  p=filedialog.askopenfilename(parent=w,initialdir=str(Path(video.get()).parent) if video.get() else folder(),filetypes=[('Βίντεο','*.mp4 *.mkv *.avi *.mov *.webm *.m4v *.ts *.MP4 *.MKV')])
  if p: video.set(p); title.set(Path(p).stem) if not title.get() else None
 help_button(f,'Επιλογή',choose_video,'Επιλέγει τοπικό βίντεο από τον δίσκο.').grid(row=4,column=2,sticky='w',padx=5)
 src=ttk.Treeview(f,columns=('url','active'),show='tree headings',height=6,selectmode='extended'); src.heading('#0',text='Πηγή'); src.heading('url',text='URL'); src.heading('active',text='Ενεργή'); src.column('#0',width=140); src.column('url',width=380); src.column('active',width=60); src.grid(row=7,column=0,columnspan=3,sticky='nsew',pady=5)
 tooltip(src,'Επίλεξε μία ή περισσότερες πηγές με Ctrl ή Shift. Χωρίς επιλογή χρησιμοποιείται η πρώτη ενεργή πηγή. Διπλό κλικ: αναζήτηση μόνο στη συγκεκριμένη πηγή.')
 def save():
  cfg['language']=lang.get(); CFG.write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf-8')
 def refresh():
  src.delete(*src.get_children());
  for i,s in enumerate(cfg['sources']): src.insert('','end',iid=str(i),text=s['name'],values=(s['url'],'Ναι' if s['enabled'] else 'Όχι'))
  select_first_active()
 def select_first_active():
  first=next((str(i) for i,s in enumerate(cfg['sources']) if s['enabled']),None)
  if first is not None:
   src.selection_set(first); src.focus(first); src.see(first)
   return (first,)
  return ()
 def selected():
  ids=src.selection() or select_first_active()
  return [cfg['sources'][int(i)] for i in ids]
 def edit(kind):
  try:
   if kind in ('add','edit'):
    ids=src.selection()
    if kind=='edit' and len(ids)!=1: raise ValueError('Επίλεξε μία πηγή.')
    old=cfg['sources'][int(ids[0])] if kind=='edit' else {}
    n=simpledialog.askstring('Πηγή','Όνομα:',initialvalue=old.get('name',''),parent=w)
    if not n: return
    u=simpledialog.askstring('Πηγή','Αρχική ιστοσελίδα:',initialvalue=old.get('url',''),parent=w)
    if not u: return
    q=simpledialog.askstring('Πηγή','URL αναζήτησης (προαιρετικό): {title}, {year}, {lang}, {imdb}, {query}',initialvalue=old.get('search_url',''),parent=w)
    if q is None: return
    item={'name':n,'url':valid_url(u),'search_url':valid_url(q) if q else '', 'enabled':old.get('enabled',True)}
    if kind=='edit': cfg['sources'][int(ids[0])]=item
    else: cfg['sources'].append(item)
   elif kind=='reset':
    if not messagebox.askyesno('Επαναφορά','Επαναφορά των πέντε προεπιλεγμένων πηγών; Οι προσωπικές πηγές θα διατηρηθούν.',parent=w): return
    cfg['sources']=defaults()+[x for x in cfg['sources'] if not any(x['url'].rstrip('/')==v['url'].rstrip('/') for v in DEFAULT)]
   elif kind=='toggle':
    for i in src.selection(): s=cfg['sources'][int(i)]; s['enabled']=not s['enabled']
   elif kind=='delete':
    ids=src.selection()
    if not ids: raise ValueError('Επίλεξε τουλάχιστον μία πηγή.')
    if not messagebox.askyesno('Διαγραφή',f'Να διαγραφούν οι επιλεγμένες πηγές ({len(ids)});',parent=w): return
    for i in sorted(map(int,ids),reverse=True): del cfg['sources'][i]
   elif kind=='import':
    p=filedialog.askopenfilename(parent=w,filetypes=[('JSON','*.json')]);
    if p:
     incoming=validate(json.loads(Path(p).read_text(encoding='utf-8')))
     if not messagebox.askyesno('Εισαγωγή','Να αντικατασταθούν οι τρέχουσες ρυθμίσεις πηγών;',parent=w): return
     cfg.update(incoming); lang.set(cfg['language'])
   elif kind=='export':
    p=filedialog.asksaveasfilename(parent=w,defaultextension='.json');
    if p: save(); Path(p).write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf-8')
   save(); refresh()
  except (OSError,ValueError,TypeError) as e: messagebox.showerror('Σφάλμα',str(e),parent=w)
 def browser(home=False,only=None):
  try:
   sources=[cfg['sources'][int(only)]] if only is not None else selected()
   if not home and not title.get().strip(): raise ValueError('Συμπλήρωσε τον τίτλο πριν την αναζήτηση.')
   if not sources: raise ValueError('Δεν υπάρχουν ενεργές πηγές.')
   for source in sources:
    u=source['url'] if home else search_url(source,title.get().strip(),year.get(),lang.get(),imdb.get())
    webbrowser.open(valid_url(u))
   status.set(f'Άνοιξαν {len(sources)} πηγές στον browser.')
   save()
  except (OSError,ValueError) as e: messagebox.showerror('Σφάλμα',str(e),parent=w)
 def double_click(event):
  if src.identify_region(event.x,event.y) not in ('tree','cell'): return
  iid=src.identify_row(event.y)
  if iid: browser(only=iid); return 'break'
 src.bind('<Double-1>',double_click)
 def start(fn,callback):
  nonlocal busy
  if busy: return
  busy=True; status.set('Εργασία σε εξέλιξη…')
  def work():
   try: q.put((callback,fn(),None))
   except Exception as e: q.put((callback,None,type(e).__name__+' — ελέγξτε σύνδεση, στοιχεία και όρια υπηρεσίας.'))
  threading.Thread(target=work,daemon=True).start()
 def poll():
  nonlocal busy
  try: cb,val,err=q.get_nowait()
  except queue.Empty: pass
  else:
   busy=False; status.set(err or 'Έτοιμο')
   if not err:
    try: cb(val)
    except Exception as e: messagebox.showerror('Σφάλμα',str(e),parent=w)
  w.after(120,poll)
 def store(data):
  nonlocal last_srt
  items=unpack(data)
  if len(items)>1:
   listing='\n'.join(f'{i+1}: {n}' for i,(n,_) in enumerate(items)); idx=simpledialog.askinteger('Επιλογή SRT',listing,parent=w,minvalue=1,maxvalue=len(items))
   if idx is None:return
   data=items[idx-1][1]
  else: data=items[0][1]
  text=shift_srt(decode(data),float(offset.get().replace(',','.')))
  v=Path(video.get()) if video.get() else None
  p=filedialog.asksaveasfilename(parent=w,initialdir=str(v.parent) if v else folder(),initialfile=v.stem+'.srt' if v else 'subtitle.srt',defaultextension='.srt',filetypes=[('SRT','*.srt')]);
  if p: Path(p).write_text(text,encoding='utf-8'); last_srt=p; status.set('Αποθηκεύτηκε σε UTF-8: '+p)
 def local():
  p=filedialog.askopenfilename(parent=w,initialdir=str(Path(video.get()).parent) if video.get() else folder(),filetypes=[('SRT/ZIP','*.srt *.zip')]);
  if p:
   try: store(Path(p).read_bytes())
   except Exception as e: messagebox.showerror('Σφάλμα',str(e),parent=w)
 def direct_download():
  u=direct.get().strip()
  if not u:
   messagebox.showinfo('Λήψη υποτίτλων','Συμπλήρωσε το απευθείας URL ενός αρχείου SRT ή ZIP.',parent=w); return
  try: valid_url(u)
  except ValueError as e: messagebox.showerror('Σφάλμα',str(e),parent=w); return
  start(lambda:request(u),store)
 emphasis=font.nametofont('TkDefaultFont').copy(); emphasis.configure(weight='bold')
 w._search_font=emphasis
 ttk.Style(w).configure('SKISearch.TButton',font=emphasis)
 def group(row,label,items):
  bar=ttk.LabelFrame(f,text=label,padding=(5,3)); bar.grid(row=row,column=0,columnspan=3,sticky='ew',pady=2)
  for label,cmd,hint in items: help_button(bar,label,cmd,hint,**({'style':'SKISearch.TButton'} if row==8 and label=='Αναζήτηση υποτίτλων' else {})).pack(side='left',padx=3)
  return bar
 group(8,'Αναζήτηση',[
  ('Αναζήτηση υποτίτλων',browser,'Ανοίγει τα αποτελέσματα για τον τίτλο στις επιλεγμένες πηγές ή στην πρώτη ενεργή, αν δεν υπάρχει επιλογή.'),
  ('Άνοιγμα ιστοσελίδων',lambda:browser(home=True),'Ανοίγει τις αρχικές σελίδες των επιλεγμένων πηγών ή της πρώτης ενεργής πηγής χωρίς αναζήτηση τίτλου.')])
 group(9,'Επεξεργασία υποτίτλων',[
  ('Τοπικοί υπότιτλοι',local,'Επιλογή τοπικού SRT ή ZIP, μετατροπή σε UTF-8 και εφαρμογή της χρονικής μετατόπισης.'),
  ('Λήψη από URL',direct_download,'Λήψη αρχείου SRT ή ZIP από το πεδίο URL αρχείου και αποθήκευση με την επιλεγμένη μετατόπιση.')])
 group(10,'Διαχείριση πηγών',[
  ('Προσθήκη',lambda:edit('add'),'Προσθέτει προσωπική πηγή με αρχική διεύθυνση και προαιρετικό πρότυπο αναζήτησης.'),
  ('Επεξεργασία',lambda:edit('edit'),'Αλλάζει όνομα, αρχική διεύθυνση και πρότυπο URL μίας επιλεγμένης πηγής.'),
  ('Ενεργή/ανενεργή',lambda:edit('toggle'),'Εναλλάσσει την κατάσταση των επιλεγμένων πηγών για τη μαζική αναζήτηση.'),
  ('Διαγραφή',lambda:edit('delete'),'Αφαιρεί τις επιλεγμένες πηγές μετά από επιβεβαίωση.'),
  ('Επαναφορά',lambda:edit('reset'),'Επαναφέρει τις πέντε προεπιλεγμένες πηγές και κρατά τις προσωπικές.')])
 advanced=ttk.Frame(f); advanced.grid(row=11,column=0,columnspan=3,sticky='ew',pady=3)
 extra=ttk.Frame(advanced); expanded=False
 def toggle_advanced():
  nonlocal expanded
  expanded=not expanded
  advanced_btn.config(text=('▾' if expanded else '▸')+' Προχωρημένες ρυθμίσεις')
  if expanded: extra.pack(side='top',anchor='w',pady=3)
  else: extra.pack_forget()
 advanced_btn=help_button(advanced,'▸ Προχωρημένες ρυθμίσεις',toggle_advanced,'Εμφανίζει ή αποκρύπτει την εισαγωγή και εξαγωγή ρυθμίσεων πηγών.')
 advanced_btn.pack(side='top',anchor='w')
 help_button(extra,'Εισαγωγή ρυθμίσεων',lambda:edit('import'),'Φορτώνει ρυθμίσεις πηγών από αρχείο JSON. Αντικαθιστά την τρέχουσα λίστα.').pack(side='left',padx=3)
 help_button(extra,'Εξαγωγή ρυθμίσεων',lambda:edit('export'),'Αποθηκεύει αντίγραφο των πηγών και της γλώσσας σε αρχείο JSON.').pack(side='left',padx=3)
 ttk.Label(f,textvariable=status,wraplength=790).grid(row=12,column=0,columnspan=3,sticky='w'); add_footer(f,13,3); refresh(); w.after(120,poll)
 def close():
  try: save()
  except OSError as e: messagebox.showerror('Ρυθμίσεις',str(e),parent=w)
  w.destroy()
 w.protocol('WM_DELETE_WINDOW',close)
