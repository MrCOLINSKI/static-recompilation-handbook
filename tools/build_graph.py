# Build the organised static-recompilation graph: merge chunk fragments, add the stage backbone, use the stages as the
# communities, write graph.json / GRAPH_REPORT.md / the semantic cache / the manifest. Run from anywhere.
import os, json, glob, sys
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # (the repository root)
from pathlib import Path
from graphify.build import build_from_json
from graphify.cluster import score_all
from graphify.analyze import god_nodes, surprising_connections, suggest_questions
from graphify.report import generate
from graphify.export import to_json
from graphify.detect import detect, save_manifest
from graphify.cache import save_semantic_cache

STAGES = [  # (id, label) in pipeline order: the backbone and the communities
    ('overview', '00 Overview and design decisions'), ('loading', '01 Loading: package, modules, image'),
    ('discovery', '02 Code discovery'), ('semantics', '03 Decoding and instruction semantics'),
    ('ir_passes', '04 Mid IR and passes'), ('codegen', '05 Code generation and ABI'),
    ('runtime', '06 Runtime and guest model'), ('floating_point', '07 Floating point'),
    ('os_hle', '08 OS reimplementation (HLE)'), ('gpu', '09 GPU and shaders'),
    ('hooks_mods', '10 Hooks, patches and mods'), ('build_cache', '11 Build, caching and PGO'),
    ('testing', '12 Testing and verification'), ('distribution', '13 Distribution and launcher')]
IDX = {s: i for i, (s, _) in enumerate(STAGES)}
FILE_STAGE = {'00': 'overview', '01': 'loading', '02': 'discovery', '03': 'semantics', '04': 'ir_passes',
              '05': 'codegen', '06': 'runtime', '07': 'floating_point', '08': 'os_hle', '09': 'gpu',
              '10': 'hooks_mods', '11': 'build_cache', '12': 'testing', '13': 'distribution', '14': 'overview',
              '15': 'runtime', '16': 'gpu', '17': 'semantics', '18': 'loading'}   # (19+: each project note spans stages)
PROJECTS = {'reference': 'reference recompiler (AArch64 / Switch 2 -> x86-64, LLVM, Vulkan)',
            'n64recomp': 'N64Recomp (MIPS / N64 -> C)', 'xenonrecomp': 'XenonRecomp (PowerPC / Xbox 360 -> C++)',
            'ps2recomp': 'PS2Recomp (MIPS R5900 / PS2 -> C++)', 'frameworks': 'recompilation frameworks and other consoles',
            'binary_lifters': 'general binary lifters (remill, rev.ng, ...)'}
# (the prompt the semantic cache is keyed by: this repo's own spec, so a cached extraction is reused only for it)
SPEC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'extract_spec.md')
TOKENS = int(os.environ.get('EXTRACT_TOKENS', '0'))


# (one problem named two ways by agents that worked independently: the first id is merged into the second)
ALIASES = {'concept_big_endian_guest': 'concept_big_endian_memory', 'concept_mips_delay_slots': 'concept_delay_slots',
           'concept_vector_units': 'concept_vector_unit'}


def normalise(d):
    """A chunk's ids through ALIASES, and every source_file as the note's file name (the repo-relative path)."""
    a = lambda i: ALIASES.get(i, i)
    for n in d['nodes']:
        n['id'] = a(n['id'])
    for e in d['edges']:
        e['source'], e['target'] = a(e['source']), a(e['target'])
    for h in d.get('hyperedges', []):
        h['nodes'] = [a(x) for x in h['nodes']]
    for x in d['nodes'] + d['edges'] + d.get('hyperedges', []):
        if x.get('source_file'):
            x['source_file'] = Path(str(x['source_file']).replace('\\', '/')).name
    d['edges'] = [e for e in d['edges'] if e['source'] != e['target']]   # (an alias can make a self-loop)
    return d


def file_stage(src):
    return FILE_STAGE.get(Path(str(src or '')).name[:2], 'overview')


def main():
    nodes, edges, hyper = {}, [], []
    chunks = sorted(glob.glob('graphify-out/.graphify_chunk_*.json'))
    for c in chunks:
        d = normalise(json.loads(Path(c).read_text(encoding='utf-8')))
        for n in d['nodes']:
            if n.get('stage') not in IDX:
                n['stage'] = file_stage(n.get('source_file'))
            old = nodes.get(n['id'])
            # (a concept several chunks name: the copy with the longest rationale wins, its stage from its defining file)
            if old is None or len(n.get('rationale') or '') > len(old.get('rationale') or ''):
                nodes[n['id']] = n
        edges += d['edges']
        hyper += d.get('hyperedges', [])
    missing = [e for e in edges if e['source'] not in nodes or e['target'] not in nodes]
    if missing:
        print(f'dropping {len(missing)} edges with a missing endpoint, e.g. {missing[:3]}')
        edges = [e for e in edges if e['source'] in nodes and e['target'] in nodes]
    sem = {'nodes': list(nodes.values()), 'edges': edges, 'hyperedges': hyper}
    Path('graphify-out/.graphify_semantic.json').write_text(json.dumps(sem, ensure_ascii=False), encoding='utf-8')
    de = detect(Path('.'))
    files = [f for f in de['files']['document']]
    print('cached', save_semantic_cache(sem['nodes'], edges, hyper, root='.', allowed_source_files=files, prompt_file=SPEC))
    # the backbone: a node per stage, chained in pipeline order, every node part_of its stage
    for i, (s, label) in enumerate(STAGES):
        nodes['stage_' + s] = {'id': 'stage_' + s, 'label': label, 'file_type': 'concept', 'stage': s, 'kind': 'stage',
                               'source_file': None, 'source_location': None,
                               'rationale': f'Pipeline stage {i}: {label[3:]}. Every node of this stage links here (part_of).'}
        if i:
            edges.append({'source': 'stage_' + STAGES[i - 1][0], 'target': 'stage_' + s, 'relation': 'feeds_into',
                          'confidence': 'EXTRACTED', 'confidence_score': 1.0, 'source_file': None, 'weight': 1.0})
    # the second axis: a hub per recompiler (a canonical concept is `general`, the reference recompiler's own `reference`)
    for n in list(nodes.values()):
        if n.get('kind') == 'stage':
            continue
        n.setdefault('project', 'general' if n['id'].startswith('concept_') else 'reference')
        edges.append({'source': n['id'], 'target': 'stage_' + n['stage'], 'relation': 'part_of',
                      'confidence': 'EXTRACTED', 'confidence_score': 1.0, 'source_file': n.get('source_file'),
                      'weight': 0.5})
        if n['project'] != 'general':
            hub = 'project_' + n['project']
            if hub not in nodes:
                nodes[hub] = {'id': hub, 'label': PROJECTS.get(n['project'], n['project']), 'file_type': 'concept',
                              'stage': 'overview', 'kind': 'project', 'project': n['project'], 'source_file': None,
                              'source_location': None,
                              'rationale': f"The {PROJECTS.get(n['project'], n['project'])}: every node it describes links here (part_of)."}
            edges.append({'source': n['id'], 'target': hub, 'relation': 'part_of', 'confidence': 'EXTRACTED',
                          'confidence_score': 1.0, 'source_file': n.get('source_file'), 'weight': 0.5})
    ex = {'nodes': list(nodes.values()), 'edges': edges, 'hyperedges': hyper, 'input_tokens': TOKENS, 'output_tokens': 0}
    Path('graphify-out/.graphify_extract.json').write_text(json.dumps(ex, ensure_ascii=False), encoding='utf-8')
    G = build_from_json(ex, root='.', directed=False)
    comm = {i: [] for i in range(len(STAGES))}
    for n in G.nodes:
        comm[IDX.get(G.nodes[n].get('stage'), 0)].append(n)
    comm = {k: v for k, v in comm.items() if v}
    labels = {i: STAGES[i][1] for i in comm}
    co = score_all(G, comm)
    gods = god_nodes(G); sur = surprising_connections(G, comm)
    q = suggest_questions(G, comm, labels)
    # (a full rebuild with new ids: the old graph is kept in graphify-out.v1, so the shrink guard has nothing to protect)
    Path('graphify-out/graph.json').unlink(missing_ok=True)
    if not to_json(G, comm, 'graphify-out/graph.json', community_labels=labels):
        raise SystemExit('graph.json not written')
    Path('graphify-out/GRAPH_REPORT.md').write_text(
        generate(G, comm, co, labels, gods, sur, de, {'input': TOKENS, 'output': 0}, '.', suggested_questions=q),
        encoding='utf-8')
    Path('graphify-out/.graphify_labels.json').write_text(json.dumps({str(k): v for k, v in labels.items()}), encoding='utf-8')
    save_manifest(de['files'], root='.', scan_corpus={f for fl in de['files'].values() for f in fl})
    kinds = {}
    for n in G.nodes:
        kinds[G.nodes[n].get('kind', '?')] = kinds.get(G.nodes[n].get('kind', '?'), 0) + 1
    print(f'Graph: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges, {len(comm)} stage communities')
    print('by kind:', dict(sorted(kinds.items(), key=lambda kv: -kv[1])))
    for k in sorted(comm):
        print(f'  {labels[k]:45s} {len(comm[k]):4d} nodes  cohesion {co[k]:.3f}')


if __name__ == '__main__':
    main()
