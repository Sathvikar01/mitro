import struct,array,wave,sys,glob
for p in glob.glob(sys.argv[1]+'/*.wav'):
    d=open(p,'rb').read(); i=12; fmt=data=None
    while i<len(d)-8:
        k,n=d[i:i+4],struct.unpack('<I',d[i+4:i+8])[0]
        if k==b'fmt ': fmt=struct.unpack('<HHI',d[i+8:i+16])
        if k==b'data': data=d[i+8:i+8+n]
        i+=8+n+n%2
    if fmt[0]!=3: continue
    a=array.array('f'); a.frombytes(data[:len(data)//4*4]); b=array.array('h',(int(max(-1,min(1,x))*32767) for x in a))
    with wave.open(p,'wb') as w: w.setnchannels(fmt[1]); w.setsampwidth(2); w.setframerate(fmt[2]); w.writeframes(b.tobytes())
print(fmt)
