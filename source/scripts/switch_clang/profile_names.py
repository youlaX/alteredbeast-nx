"""profile_names.py in.txt out.txt: a profile recorded on Windows (llvm-profdata merge -text) with the function names the Switch's compiler gives.
std::size_t and the 64-bit numbers are `y`/`x` (long long) in a mangled name on Windows and `m`/`l` (long) on the Switch; without this every
function that takes one counted as never recorded."""
import re,sys
def switch(n):
    out=[]; i=0; k=len(n)
    while i<k:
        c=n[i]
        if c=='L' and i+1<k and n[i+1].islower():          # a literal: Lj32E
            j=n.find('E',i); lit=n[i:j+1] if j>0 else n[i:]
            if re.fullmatch(r'L[a-z]n?\d+E',lit): out.append(lit[0]+{'y':'m','x':'l'}.get(lit[1],lit[1])+lit[2:]); i=j+1; continue
        if c in 'CD' and i+1<k and n[i+1].isdigit() and not (i+2<k and n[i+2].isdigit()): out.append(n[i:i+2]); i+=2; continue  # constructors
        m=re.match(r'S[0-9A-Z]*_|T[0-9]*_|A\d+_|S[a-z]|E_\d+|E\d+_(?=[^A-Z]|$)|D[a-z]',n[i:])
        if m: out.append(m.group(0)); i+=len(m.group(0)); continue
        if c.isdigit():
            m=re.match(r'\d+',n[i:]); q=int(m.group(0)); e=i+len(m.group(0))+q; out.append(n[i:e]); i=e; continue
        out.append({'y':'m','x':'l'}.get(c,c)); i+=1
    return ''.join(out)
if __name__=='__main__':
    L=open(sys.argv[1],encoding='utf-8',newline='').read().split('\n'); n=0; seen=set()
    for i in range(len(L)-1):
        if L[i+1].startswith('# Func Hash:'):
            a,s,b=L[i].rpartition('_Z')
            if s and (a=='' or a.endswith((':',';'))):
                new=a+s+switch(b)
                if new!=L[i]: L[i]=new; n+=1
    open(sys.argv[2],'w',encoding='utf-8',newline='').write('\n'.join(L)); print(n,'names changed')
