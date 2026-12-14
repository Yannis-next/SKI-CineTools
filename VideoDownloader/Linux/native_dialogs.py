"""Native file dialogs, with Tk fallback when Zenity is unavailable."""
import sys, shutil, subprocess
from pathlib import Path
from tkinter import filedialog, messagebox

def choose(kind, **kw):
    native=getattr(filedialog,kind)
    if not sys.platform.startswith('linux') or not shutil.which('zenity'):
        return native(**kw)
    args=['zenity','--file-selection','--title='+kw.get('title', {'askdirectory':'Επιλογή φακέλου','askopenfilename':'Επιλογή αρχείου','asksaveasfilename':'Αποθήκευση αρχείου'}[kind])]
    folder=Path(kw.get('initialdir') or Path.home()).expanduser()
    if not folder.is_dir(): folder=Path.home()
    args+=['--filename='+str(folder)+'/'+kw.get('initialfile','')]
    if kind=='askdirectory': args+=['--directory']
    if kind=='asksaveasfilename': args+=['--save']
    for label,patterns in kw.get('filetypes',[]):
        args+=['--file-filter='+label+' | '+patterns]
    if kw.get('filetypes'): args+=['--file-filter=Όλα τα αρχεία | *']
    try:
        p=subprocess.run(args,capture_output=True,text=True)
    except OSError: return native(**kw)
    if p.returncode==1: return ''
    if p.returncode!=0: return native(**kw)
    value=p.stdout.rstrip('\n')
    if kind=='asksaveasfilename' and value:
        if not Path(value).suffix and kw.get('defaultextension'): value+=kw['defaultextension']
        if Path(value).exists() and not messagebox.askyesno('Αντικατάσταση','Το αρχείο υπάρχει. Να αντικατασταθεί;',parent=kw.get('parent')): return ''
    return value

def askopenfilename(**kw): return choose('askopenfilename',**kw)
def asksaveasfilename(**kw): return choose('asksaveasfilename',**kw)
def askdirectory(**kw): return choose('askdirectory',**kw)
