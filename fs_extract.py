import struct,sys,re
d=open(sys.argv[1],'rb').read()
i=d.find(b'DATA\x00DATA\\'); i = i if i>=0 else d.find(b'data\x00data\\')
h=struct.unpack('<6I',d[i-24:i]); nd,nf=h[3],h[5]
dirs=[];p=i
while len(dirs)<nd:
    e=d.index(b'\0',p); dirs.append(d[p:e].decode('latin1')); p=e+1
fn=[];q=p
while len(fn)<nf:
    e=d.index(b'\0',q); fn.append(d[q:e].decode('latin1')); q=e+1
recs=[struct.unpack('<5I',d[q+20*k:q+20*k+20]) for k in range(nf)]
def unlzss(src,outlen):
    ring=bytearray(b' '*4096); r=4078; out=bytearray(); s=0; flags=0
    while len(out)<outlen and s<len(src):
        flags>>=1
        if not flags&0x100:
            flags=src[s]|0xff00; s+=1
        if flags&1:
            c=src[s]^0xd4; s+=1; out.append(c); ring[r]=c; r=(r+1)&4095
        else:
            if s+1>=len(src): break
            a=src[s]; b=src[s+1]; s+=2
            off=a|((b&0xf0)<<4); ln=(b&0x0f)+3
            for k in range(ln):
                c=ring[(off+k)&4095]; out.append(c); ring[r]=c; r=(r+1)&4095
    return bytes(out[:outlen])
pat=re.compile(sys.argv[2],re.I)
for k,(off,cs,us,di,t) in enumerate(recs):
    full=dirs[di]+'\\'+fn[k]
    if pat.search(full):
        raw=d[off:off+cs]
        hl=struct.unpack("<I",raw[:4])[0] if cs!=us else 0
        data=unlzss(raw[hl:],us) if cs!=us else bytes(b^0xd4 for b in raw)
        print(f"== {full} comp={cs} size={us} got={len(data)}")
        if len(sys.argv)>3:
            import os; out=os.path.join(sys.argv[3],full.replace('\\','_')); open(out,'wb').write(data)
