#!/usr/bin/env Rscript

args <- commandArgs(trailingOnly = TRUE)
value_after <- function(flag, default = NULL) {
  i <- which(args == flag)
  if (!length(i) || tail(i,1) == length(args)) default else args[[tail(i,1) + 1L]]
}
has_flag <- function(flag) flag %in% args
script_file <- grep("^--file=", commandArgs(FALSE), value = TRUE)
script_path <- if (length(script_file)) sub("^--file=", "", script_file[[1]]) else "pipeline.R"
script_path <- gsub("~+~", " ", script_path, fixed=TRUE)
script_path <- normalizePath(script_path,winslash="/",mustWork=TRUE)
options(warn=1) # Preserve every actual warning in stdout/stderr.
root_dir <- normalizePath(dirname(dirname(script_path)), winslash = "/", mustWork = TRUE)

known <- c(
  "--config", "--module", "--result-dir", "--work-dir", "--qc-role", "--qc-filter",
  "--qc-rsd-cutoff", "--drift-correction", "--normalization", "--run-order-adjustment",
  "--significance", "--company-comparison", "--detection-rate", "--fc-cutoff", "--p-cutoff",
  "--fdr-cutoff", "--force", "--dry-run", "--threads", "--check"
)
unknown <- args[grepl("^--", args) & !args %in% c(known, "--help")]
if (length(unknown)) stop("Unknown option: ", paste(unique(unknown), collapse = ", "), call. = FALSE)
if (has_flag("--help")) {
  cat("LC-MS 模板\n", "Usage: Rscript scripts/pipeline.R --config config/project.yml --module MODULE [options]\n", "Modules: audit inventory xcms preprocess plots annotate stats pathway report all\n", sep = "")
  quit(status = 0)
}

source(file.path(root_dir, "R", "template_contract.R"), local = TRUE)
source(file.path(root_dir, "R", "metabo_core.R"), local = TRUE)
opts <- list(
  root_dir = root_dir,
  config_file = normalizePath({ p <- value_after("--config", "config/project.yml"); if (grepl("^/", p)) p else file.path(root_dir, p) }, winslash = "/", mustWork = TRUE),
  module = value_after("--module", "all"),
  result_dir = value_after("--result-dir", NULL),
  work_dir = value_after("--work-dir", "work"),
  qc_role = value_after("--qc-role", NULL),
  qc_filter = value_after("--qc-filter", NULL),
  qc_rsd_cutoff = value_after("--qc-rsd-cutoff", NULL),
  drift_correction = value_after("--drift-correction", NULL),
  normalization = value_after("--normalization", NULL),
  run_order_adjustment = value_after("--run-order-adjustment", NULL),
  significance = value_after("--significance", NULL),
  company_comparison = value_after("--company-comparison", NULL),
  detection_rate = value_after("--detection-rate", NULL),
  fc_cutoff = value_after("--fc-cutoff", NULL),
  p_cutoff = value_after("--p-cutoff", NULL),
  fdr_cutoff = value_after("--fdr-cutoff", NULL),
  threads = value_after("--threads", NULL),
  force = has_flag("--force"),
  dry_run = has_flag("--dry-run")
)
if (identical(opts$module, "plots-only")) { metabo_run(opts); quit(status = 0) }
contract <- metabo_validate(opts$config_file,root_dir,opts$result_dir)
modules <- c("audit","inventory","xcms","preprocess","plots","annotate","stats","pathway","report","all","upstream","downstream")
if(!opts$module %in% modules) stop("Unknown module: ",opts$module)
if(!requireNamespace("digest",quietly=TRUE)||!requireNamespace("jsonlite",quietly=TRUE)) stop("Need digest and jsonlite")
sha <- function(path) digest::digest(file=path,algo="sha256",serialize=FALSE)
code_files <- c(script_path,file.path(root_dir,"R",c("metabo_core.R","template_contract.R","figure_style.R","figure_style.json")))
style_text<-readLines(file.path(root_dir,"R","figure_style.R"))
profile_line<-grep("^PFOS_PROFILE_RELATIVE <-",style_text,value=TRUE)
if(length(profile_line)==1L) code_files<-c(code_files,normalizePath(file.path(root_dir,"R",sub('.*"([^" ]+)".*','\\1',profile_line)),mustWork=TRUE))
code_files <- unique(code_files[file.exists(code_files)])
file_sig <- function(paths) setNames(vapply(paths,sha,character(1)),paths)
input_hash <- file_sig(contract$files);code_hash <- file_sig(code_files)
sig_opts <- opts[setdiff(names(opts),c("module","force","dry_run","result_dir","work_dir","root_dir"))]
sig <- digest::digest(list(options=sig_opts,inputs=input_hash,code=code_hash),algo="sha256")
work_root <- if (grepl("^/",opts$work_dir)) opts$work_dir else file.path(root_dir,opts$work_dir)
receipt_file <- file.path(contract$result,"01_audit","producer.json")
validate_receipt <- function() {
 if(!file.exists(receipt_file)) stop("Missing producer receipt; legacy outputs are unverified")
 rec<-jsonlite::read_json(receipt_file,simplifyVector=TRUE)
 if(!identical(rec$status,"COMPLETED")) stop("Producer not COMPLETED")
 if(!identical(rec$input_signature,sig)) stop("STALE inputs, code or analysis options")
 out<-unlist(rec$output_sha256)
 if(!length(out)||any(!file.exists(file.path(contract$result,names(out))))) stop("Producer outputs missing")
 actual<-file_sig(file.path(contract$result,names(out)))
 if(!identical(unname(actual),unname(out))) stop("Producer output SHA mismatch")
 work_out<-unlist(rec$work_output_sha256)
 if(!length(work_out)||any(!file.exists(file.path(work_root,names(work_out))))) stop("Producer work objects missing")
 if(!identical(unname(file_sig(file.path(work_root,names(work_out)))),unname(work_out))) stop("Producer work object SHA mismatch")
 invisible(TRUE)
}
if(has_flag("--check")) { validate_receipt();cat("PASS input/code/producer/output verification; read-only\n");quit(status=0) }
if(opts$dry_run) {cat("PASS explicit input validation; no files written\n");quit(status=0)}
if(dir.exists(contract$result)&&length(list.files(contract$result,all.files=FALSE))) {
 if(!file.exists(receipt_file)) stop("Nonempty output has no producer receipt; use transactional all or a new result_dir")
 previous<-jsonlite::read_json(receipt_file,simplifyVector=TRUE)
 if(!identical(previous$input_signature,sig)) stop("STALE output producer identity; use a fresh result_dir")
 if(!identical(previous$status,"COMPLETED")) stop("Prior producer failed or incomplete")
 validate_receipt()
}
dir.create(dirname(receipt_file),recursive=TRUE,showWarnings=FALSE)
rec<-list(status="RUNNING",scope="feature_processing_annotation_statistics",module=opts$module,input_signature=sig,inputs_sha256=as.list(input_hash),code_sha256=as.list(code_hash),command=commandArgs(),started_at=format(Sys.time(),tz="UTC",usetz=TRUE))
jsonlite::write_json(rec,receipt_file,pretty=TRUE,auto_unbox=TRUE)
tryCatch({
 metabo_run(opts)
 if(!identical(input_hash,file_sig(contract$files))||!identical(code_hash,file_sig(code_files))) stop("Inputs or executed code changed during production")
 paths<-list.files(contract$result,recursive=TRUE,full.names=TRUE); paths<-paths[!dir.exists(paths)&paths!=receipt_file]
 # Rendered media are checked by the figure receipt; producer freezes scientific tables/objects.
 paths<-paths[grepl("[.](csv|tsv|rds)$",paths)]
 relative<-substring(paths,nchar(contract$result)+2L)
 rec$output_sha256<-as.list(setNames(vapply(paths,sha,character(1)),relative))
 work_paths<-list.files(work_root,pattern="[.]rds$",recursive=TRUE,full.names=TRUE)
 work_paths<-work_paths[grepl("/(02_peak_table|03_qc)/",work_paths)]
 rec$work_output_sha256<-as.list(setNames(vapply(work_paths,sha,character(1)),substring(work_paths,nchar(work_root)+2L)))
 if(!file.exists(file.path(work_root,"03_qc/processed_data.rds")))stop("Required processed work object missing")
 required<-if(opts$module=="all")c("02_peak_table/tables/abundance_matrix_detected.csv",paste0("04_statistics/tables/",contract$config$case_group,"_vs_",contract$config$control_group,"_differential_features.csv"),"05_annotation/tables/annotation_full.csv") else character()
 if(any(!file.exists(file.path(contract$result,required))))stop("Producer exited without required artifacts")
 rec$status<-"COMPLETED";rec$exit_code<-0L;rec$finished_at<-format(Sys.time(),tz="UTC",usetz=TRUE)
 jsonlite::write_json(rec,receipt_file,pretty=TRUE,auto_unbox=TRUE)
},error=function(e){rec$status<-"FAILED";rec$exit_code<-1L;rec$error<-conditionMessage(e);rec$finished_at<-format(Sys.time(),tz="UTC",usetz=TRUE);jsonlite::write_json(rec,receipt_file,pretty=TRUE,auto_unbox=TRUE);stop(e)})
