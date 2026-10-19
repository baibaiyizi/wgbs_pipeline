#!/usr/bin/env Rscript
# 作者提供的 raw counts 与注释直接汇总；不重新聚类或挑选条件分离的细胞。
suppressPackageStartupMessages(library(SingleCellExperiment))
suppressPackageStartupMessages(library(Matrix))
args <- commandArgs(TRUE)
if (length(args)!=2) stop("usage: prepare_kang.R source.Rda output_dir")
out <- args[2]
if (dir.exists(out)) stop("output_dir already exists")
env <- new.env()
loaded <- load(args[1], envir=env)
objects <- lapply(loaded, function(x) env[[x]])
sce <- objects[[which(vapply(objects, inherits, logical(1), "SingleCellExperiment"))[1]]]
if (is.null(sce)) stop("No SingleCellExperiment")
md <- as.data.frame(colData(sce), stringsAsFactors=FALSE)
required <- c("ind","stim","cell","multiplets")
stopifnot(all(required %in% names(md)))
for (x in required) md[[x]] <- as.character(md[[x]])
stopifnot(setequal(unique(md$stim),c("ctrl","stim")))
library_id <- ifelse(md$stim=="ctrl","GSM2560248","GSM2560249")
barcode <- paste(library_id,colnames(sce),sep=":")
stopifnot(!anyDuplicated(barcode))
known <- !is.na(md$ind) & !(tolower(md$ind) %in% c("","na","nan","unknown","unassigned"))
singlet <- !is.na(md$multiplets) & tolower(md$multiplets)=="singlet"
annotated <- !is.na(md$cell) & md$cell!=""
keep <- known & singlet & annotated
if (!any(keep)) stop("No eligible cells; inspect source multiplets labels")
sample <- ifelse(known,paste(md$ind,md$stim,sep="_"),"unknown")
ct <- ifelse(annotated,md$cell,"unknown")
reason <- ifelse(!known,"unknown_subject",ifelse(!singlet,"not_singlet",ifelse(!annotated,"missing_annotation","included")))
dir.create(out,recursive=TRUE)
write_tsv <- function(x,name) write.table(x,file.path(out,name),sep="\t",quote=FALSE,row.names=FALSE,na="NA")
inc <- data.frame(cell_id=barcode,library_id,fragment_id=library_id,sample_id=sample,
                  subject_id=ifelse(known,md$ind,"unknown"),condition=md$stim,cell_type=ct,
                  included=keep,reason,source_multiplets=md$multiplets)
write_tsv(inc,"cell_inclusion.tsv")
meta <- unique(data.frame(sample_id=sample[keep],subject_id=md$ind[keep],condition=md$stim[keep],
                          sample_batch=library_id[keep],unit_type="individual"))
meta <- meta[order(meta$subject_id,meta$condition),]
stopifnot(!anyDuplicated(meta$sample_id),nrow(meta)==16,length(unique(meta$subject_id))==8)
write_tsv(meta,"sample_metadata.tsv")
types <- sort(unique(ct[keep]))
tab <- as.data.frame(table(factor(sample[keep],levels=meta$sample_id),factor(ct[keep],levels=types)),stringsAsFactors=FALSE)
names(tab) <- c("sample_id","cell_type","n_cells")
write_tsv(tab,"cell_type_counts.tsv")
mat <- counts(sce)[,keep,drop=FALSE]
if (any(mat@x<0 | mat@x!=floor(mat@x))) stop("raw counts must be nonnegative integers")
gene <- rownames(mat)
if (anyDuplicated(gene)) stop("duplicate gene identifiers")
key <- paste(sample[keep],ct[keep],sep="::")
groups <- sort(unique(key))
membership <- sparseMatrix(i=seq_along(key),j=match(key,groups),x=1,dims=c(length(key),length(groups)))
pb <- as.matrix(t(mat %*% membership))
colnames(pb) <- gene
splitkey <- strsplit(groups,"::",fixed=TRUE)
pbmeta <- data.frame(sample_id=vapply(splitkey,`[`,"",1),cell_type=vapply(splitkey,`[`,"",2))
con <- gzfile(file.path(out,"pseudobulk_counts.tsv.gz"),"wt")
write.table(cbind(pbmeta,as.data.frame(pb,check.names=FALSE)),con,sep="\t",quote=FALSE,row.names=FALSE)
close(con)
write_tsv(data.frame(gene_id=gene,as.data.frame(rowData(sce))),"gene_metadata.tsv")
write_tsv(as.data.frame(table(reason)),"preparation_summary.tsv")
writeLines(capture.output(sessionInfo()),file.path(out,"R_session_info.txt"))
