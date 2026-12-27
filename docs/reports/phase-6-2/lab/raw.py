"""Runs the harness and prints the raw replies that the checks refuse."""
import sys,json
sys.path.insert(0,"C:/Users/arsat/.serene-lab/wt62/backend")
from mitro.ai import answers
from mitro.ai.validation import InvalidAnswer
old=answers.check_answer; bad=[]
def check(raw,*a,**k):
    try: return old(raw,*a,**k)
    except InvalidAnswer as e: bad.append({"why":str(e),"raw":raw}); raise
answers.check_answer=check
from scripts import language_eval
try: language_eval.main()
finally: json.dump(bad,open("C:/Users/arsat/.serene-lab/runs/raw.json","w",encoding="utf8"),ensure_ascii=False,indent=1)
