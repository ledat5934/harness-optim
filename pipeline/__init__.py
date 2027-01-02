"""The pipeline of docs/pipeline_design.md, seven steps, the same for every benchmark; it starts from H0 and uses one model in every role.

  tasks.py     steps 1 and 2: stored runs, the split into a search part and a sealed part, never / sometimes / always solved, scores, cheap signals
  harness.py   a harness as H0 plus a list of parts found by the pipeline
  places.py    what a large edit may be (search tool, new tools, core, companion program, final step): interface text, checks, a try, a screen on stored runs
  explore.py   steps 2a.2, 3b, 4b, 4c, 4d: broad search over the groups of components, a second measurement, depth where it pays
  small.py     steps 2b, 3a, 4a, 5: replay from milestones, small edits, forks at the first changed call
  decide.py    steps 5 and 6: the sealed part, the merge of what was accepted, pruning
  run.py       the cycles and step 7
"""
