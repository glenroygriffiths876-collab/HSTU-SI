import argparse
from getpass import getpass
import json
import os
from .migrate import seed
from .maintenance import account,backup,restore,check_database
from .staff_access import MAX_PROFILE_BYTES, activate_staff
from .store import initialize

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description="HSTU repository administration")
    commands=parser.add_subparsers(dest="action",required=True)
    commands.add_parser("migrate")
    p=commands.add_parser("activate-staff",help="Activate an individually issued staff login")
    p.add_argument("profile",type=argparse.FileType("rb"),help="Private account file, or - for standard input")
    for cmd in ("create-admin","reset-password"):
        p=commands.add_parser(cmd);p.add_argument("username");p.add_argument("--name",default="Repository administrator")
    commands.add_parser("backup")
    p=commands.add_parser("restore");p.add_argument("source");p.add_argument("new_directory")
    p=commands.add_parser("verify-backup");p.add_argument("source")
    p=commands.add_parser("serve");p.add_argument("--bind",default="127.0.0.1");p.add_argument("--port",type=int,default=8080)
    args=parser.parse_args()
    if args.action=="migrate":
        print(json.dumps(seed(),indent=2))
    elif args.action=="activate-staff":
        try:
            with args.profile as stream:
                activated=activate_staff(stream.read(MAX_PROFILE_BYTES+1))
        except ValueError as exc:
            parser.error(str(exc))
        print("Staff account activated." if activated else "This staff account was already activated.")
    elif args.action in ("create-admin","reset-password"):
        initialize()
        p=getpass("New passphrase: ")
        if p!=getpass("Confirm passphrase: "):
            parser.error("The passphrases did not match.")
        account(args.username,args.name,p,reset=args.action=="reset-password")
        print("Account updated.")
    elif args.action=="backup":
        print(backup())
    elif args.action=="restore":
        restore(args.source,args.new_directory);print("Restored and verified in "+args.new_directory)
    elif args.action=="verify-backup":
        from pathlib import Path
        print("Verified media objects:",check_database(Path(args.source).resolve()))
    else:
        import uvicorn
        seed()
        uvicorn.run("cms.app:app",host=args.bind,port=args.port,proxy_headers=False,server_header=False,access_log=False)
if __name__=="__main__":
    main()
