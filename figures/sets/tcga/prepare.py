"""Freeze the exact 23-sample Marsilea/cBioPortal teaching subset, with all event types."""
from pathlib import Path
import sys
import pandas as pd
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/"scripts"))
from public_data import fetch,freeze
COMMIT="717a411219dc5119e8a019db130c2c5357b5591a"
CODE_COMMIT="05620dbe94415dddf3cc8d4abf7e4408deadbbe2"
EVENTS={"Amplification":"Amplification","amp_rec":"Amplification","homdel_rec":"Deep deletion",
"Truncating mutation (putative driver)":"Truncating driver","Truncating mutation (putative passenger)":"Truncating passenger",
"Missense Mutation (putative driver)":"Missense driver","Missense Mutation (putative passenger)":"Missense passenger",
"sv_rec":"Structural variant","sv":"Structural variant","splice":"Splice","mRNA High":"mRNA high","mRNA Low":"mRNA low"}


def prepare():
    records=[];raw={}
    for name in ["cna","mrna_exp","methyl_exp","clinical"]:
        p=fetch(ROOT,"Marsilea-viz/marsilea-data",COMMIT,f"oncoprint/{name}.csv",records,license="public cBioPortal TCGA teaching subset; separate data license not declared in repository")
        raw[name]=pd.read_csv(p,index_col=0)
    for p in ["LICENSE","docs/examples/Gallery/plot_oncoprint.py","src/marsilea/dataset.py"]:
        fetch(ROOT,"Marsilea-viz/marsilea",CODE_COMMIT,p,records,license="MIT")
    events=raw["cna"].copy();events["event_class"]=events.event.map(EVENTS)
    if events.event_class.isna().any():raise ValueError("Unknown event class")
    clinical=raw["clinical"].T.rename_axis("sample").reset_index()
    clinical["Mutation Count"]=pd.to_numeric(clinical["Mutation Count"])
    genes=events.groupby("track")["sample"].nunique().sort_values(ascending=False,kind="stable").index.tolist()
    known=set(clinical["sample"])
    if set(events["sample"])-known:raise ValueError("Unmatched clinical samples")
    presence=events.groupby(["track","sample"]).size().unstack(fill_value=0).reindex(index=genes,columns=clinical["sample"],fill_value=0)>0
    order=sorted(known,key=lambda sample:tuple(-int(v) for v in presence[sample])+ (sample,))
    clinical=clinical.set_index("sample").loc[order].reset_index();clinical["position"]=range(len(order))
    gtable=pd.DataFrame({"gene":genes,"position":range(len(genes)),"samples_with_event":[int(presence.loc[g].sum()) for g in genes]})
    frames={"events":events,"samples":clinical,"genes":gtable}
    for name in ["mrna_exp","methyl_exp"]:
        frame=raw[name]
        if set(frame.columns)!=known:raise ValueError("Multi-modal sample mismatch")
        frames[name]=frame.rename_axis("feature").reset_index().melt(id_vars="feature",var_name="sample",value_name="value")
    freeze(ROOT,frames,records,{"status":"author_processed_data_redraw","paper":"https://doi.org/10.1186/s13059-024-03469-3",
        "source_cohort":"Breast Invasive Carcinoma (TCGA, PanCancer Atlas), cBioPortal subset supplied by Marsilea",
        "independent_unit":"23 selected patient sample identifiers; descriptive example, not a representative cohort",
        "ordering":"genes by altered-sample count; patients lexicographically by event-presence vector and ID, same order for every track",
        "event_mapping":EVENTS,"absence":"no event in provided table; not a claim of complete genomic normality",
        "methylation":"author beta values; probes remain distinct from gene expression",
        "scope":"Source example redraw, no differential analysis, survival estimate or mechanism inference"})

if __name__=="__main__":prepare()
