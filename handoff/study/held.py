"""held.py: the presets with the pedal in, S, against 2.2.1 and against 2.2.1 HELD (its overdrive's two coupling capacitors not charged by the gates, X77)"""
from cmp221 import *
x="8=33,16=18.3,29=3,36=33,34=1,32=1.43e-7"
for nm in ("Tape","Honey"):
    print("against 2.2.1:      ",end=""); compare(nm,S8[nm],H+"cliP",x); print("against 2.2.1 HELD: ",end=""); compare(nm,S8[nm],H+"cliP",x,ref=(H+"cliR","77=1"))
