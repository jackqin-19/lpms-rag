"""Plan or explicitly apply a frozen resource package to its original live revisions."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rag_system.services.resource_export import load_published_snapshot, json_bytes
from rag_system.services.resource_sync import build_sync_plan, apply_sync_plan

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--publish',action='store_true')
    parser.add_argument('--review-note',default='')
    args=parser.parse_args()
    if not args.output.resolve().is_relative_to((Path(__file__).resolve().parents[1]/'output').resolve()):
        parser.error('含正文的同步记录只写本机output目录，不写代码或文档区')
    if args.output.exists():parser.error('记录已存在；使用新文件名')
    if args.publish and not args.apply:parser.error('发布必须明确同时指定--apply')
    if args.apply and not args.review_note.strip():parser.error('应用必须记录核对范围')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    plan=build_sync_plan(args.package,load_published_snapshot())
    result=apply_sync_plan(plan,args.review_note,args.publish) if args.apply else {'database_modified':False}
    args.output.write_bytes(json_bytes({'plan':plan,'result':result}))
    print(json.dumps({'sources':len(plan['sources']),
        'withheld_units':sum(u['metadata']['retrieval_status']=='withheld' for s in plan['sources'] for u in s['units']),
        'context_linked_units':sum(bool(u['metadata']['context_requirements']) for s in plan['sources'] for u in s['units']),
        'applied':args.apply,'published':args.publish,'professional_acceptance':False},ensure_ascii=False))
