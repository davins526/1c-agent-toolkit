"""Conservative candidates from indexed Designer exports. No BSL is executed."""
from collections import deque
import re

from knowledge import TOKENS, WORD, EDGES, module_name


def annotations(path, code):
    # Replace literals and comments without moving line numbers or storing the text.
    masked = TOKENS.sub(lambda m: re.sub(r"[^\n]", " ", m[0]) if m["ignored"] else m[0], code)
    module = module_name(path)
    header = re.compile(rf"\b(?:Процедура|Функция|Procedure|Function)\s+({WORD})\s*\([^)]*\)\s*(Экспорт\b|Export\b)?", re.I)
    if "/commonmodules/" in ("/"+path.casefold()):
        for match in header.finditer(masked):
            if match[2]:
                yield "export", module+"."+match[1], masked.count("\n",0,match.start())+1, module
    server = {m[1].casefold() for m in re.finditer(
        rf"&(?:НаСервере(?:БезКонтекста)?|AtServer(?:NoContext)?)\s+(?:Процедура|Функция|Procedure|Function)\s+({WORD})",masked,re.I)}
    loop = 0
    calls = set()
    scan = re.compile(rf"\b(?:(?P<start>цикл|do)|(?P<end>конеццикла|enddo))\b|"
                      rf"(?P<call>{WORD})\s*\(",re.I)
    for line, fragment in enumerate(masked.splitlines(),1):
        if re.search(r"\b(?:Процедура|Функция|Procedure|Function)\s+",fragment,re.I):
            loop = 0
            calls.clear()
            continue
        for m in scan.finditer(fragment):
            if m["start"]:
                loop += 1
                continue
            if m["end"]:
                loop = max(0,loop-1)
                continue
            name = m["call"].casefold()
            rule = None
            if name in server:
                if loop or name in calls:
                    rule = "server-in-loop" if loop else "repeated-server"
                calls.add(name)
            elif loop and name in ("выполнить","execute","выполнитьпакет","executebatch","выбрать","select"):
                rule = "query-in-loop"
            elif loop and name in ("записать","write","получитьобъект","getobject","найтипокоду","findbycode",
                                    "найтипоссылке","выгрузить","unload","найтипонаименованию","findbydescription"):
                rule = "expensive-in-loop"
            if rule:
                yield "risk", module+"."+m["call"],line,rule


def review(db, mode, term, limit, depth):
    if mode in ("analyze","bsp"):
        kind = "risk" if mode=="analyze" else "export"
        rows = db.execute("SELECT path,line,name,detail FROM symbols WHERE kind=? AND instr(key,?)>0 "
                          "ORDER BY path,line LIMIT ?",(kind,term,limit+1)).fetchall()
        return dict(matches=[dict(path=p,line=n,name=k,hint=d) for p,n,k,d in rows[:limit]],
                    truncated=len(rows)>limit, candidate_only=True)
    queue, visited, hits, seen = deque([(term,1)]), set(), [], set()
    checks = {"compile"}
    while queue:
        target, level = queue.popleft()
        if target in visited:
            continue
        visited.add(target)
        # Also follow forward edges from a document to the registers it writes.
        sql = (f"SELECT path,line,kind,name,detail FROM symbols WHERE (kind IN {EDGES} AND "
               "(key=? OR substr(key,-length(?)-1)='.'||?)) OR (kind='register' AND fold(detail)=?) "
               "ORDER BY path,line,kind,name LIMIT ?")
        for p,n,k,name,owner in db.execute(sql,(target,target,target,target,limit+1)):
            if (p,n,k,name,owner) in seen:
                continue
            if len(hits)>=limit:
                return dict(matches=hits,truncated=True,checks=sorted(checks))
            seen.add((p,n,k,name,owner))
            hits.append(dict(path=p,line=n,kind=k,name=name,caller=owner,depth=level))
            checks.update({"right":["allowed-role","denied-role"],"handler":["ui-click","ui-result"],
                           "register":["posting","movements","duplicate-import"],"query":["query-result"],
                           "type":["metadata-compatibility"],"call":["caller-regression"],"use":["object-read"]}[k])
            if level < depth:
                queue.append(((name if k=="register" and owner.casefold()==target else owner).casefold(),level+1))
    return dict(matches=hits,truncated=False,checks=sorted(checks))
