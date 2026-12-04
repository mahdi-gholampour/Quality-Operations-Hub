"""Initialize a fictional database, run the local web UI or evaluate routing."""
import argparse
import json
from pathlib import Path
import secrets
import sqlite3
import sys

from .db import require_schema
from .demo import seed
from .routing import evaluate


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    init=sub.add_parser("init",help="create a new synthetic database and random local accounts")
    init.add_argument("--db",type=Path,required=True)
    serve=sub.add_parser("serve",help="local demonstration server (loopback only)")
    serve.add_argument("--db",type=Path,required=True)
    serve.add_argument("--port",type=int,default=8000)
    recovery=sub.add_parser("rehearse-recovery",help="run a temporary fictional SQLite recovery exercise")
    recovery.add_argument("--output",type=Path)
    ev=sub.add_parser("evaluate-routing",help="evaluate on fixed synthetic notes")
    ev.add_argument("--output",type=Path)
    ev.add_argument("--suite",choices=("basic","challenge"),default="basic")
    args=p.parse_args(argv)
    try:
        if args.command=="init":
            credentials=seed(args.db)
            print("Fictional local accounts (new random passwords; keep locally):")
            for role,password in credentials.items():
                print(f"{role}: {password}")
        elif args.command=="serve":
            require_schema(args.db)
            if not 1024<=args.port<=65535:
                raise ValueError("Use a port between 1024 and 65535.")
            from .web import create_app
            app=create_app(args.db,secret_key=secrets.token_hex(32))
            app.run(host="127.0.0.1",port=args.port,debug=False,use_reloader=False)
        else:
            if args.command=="rehearse-recovery":
                from .recovery import rehearse
                data=rehearse()
            else:
                data=evaluate(args.suite)
            result=json.dumps(data,indent=2,allow_nan=False)+"\n"
            if args.output:
                with args.output.open("x",encoding="utf-8") as stream:
                    stream.write(result)
            else:
                print(result,end="")
    except sqlite3.Error:
        print("Quality Hub: database unavailable or invalid.",file=sys.stderr)
        return 2
    except (OSError,ValueError,RuntimeError) as exc:
        print(f"Quality Hub: {exc}",file=sys.stderr)
        return 2
    return 0


if __name__=="__main__":
    raise SystemExit(main())
