import json,sys
for n in sys.argv[1:]:
    s=json.load(open(f"C:/Users/arsat/.serene-lab/runs/{n}.json",encoding="utf-8"))["summary"]
    print(n,s["store"],{k:v for k,v in s["answers"].items() if not isinstance(v,(dict,list))},s["seconds"],s["total_seconds"])
    print("  ",{k:(v["calls"],v["inr"],v["failed"]) for k,v in s["costs"].items()}, s["rejected"], str(s["problems"])[:300])
