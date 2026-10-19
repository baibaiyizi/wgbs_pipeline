#!/usr/bin/env Rscript
# Freeze only verified centWave peaks and aligned RT from a completed prior run.
args<-commandArgs(TRUE)
arg<-function(flag){i<-match(flag,args);if(is.na(i)||i==length(args))stop("Missing ",flag);args[i+1L]}
root<-normalizePath(arg("--root"),mustWork=TRUE)
suppressPackageStartupMessages(library(xcms))
sha<-function(p)digest::digest(file=p,algo="sha256",serialize=FALSE)
cfg<-yaml::read_yaml(normalizePath(arg("--config"),mustWork=TRUE))
source_result<-file.path(root,cfg$result_dir)
old<-jsonlite::read_json(file.path(source_result,"01_audit/producer.json"),simplifyVector=FALSE)
if(!identical(old$status,"COMPLETED"))stop("Prior producer incomplete")
resolve<-function(x)if(startsWith(x,"/"))x else file.path(root,x)
fmap<-read.delim(resolve(cfg$input$mzml_manifest),stringsAsFactors=FALSE)
raw<-setNames(lapply(vapply(fmap$file,resolve,character(1)),sha),vapply(fmap$file,resolve,character(1)))
for(path in names(raw))if(!identical(raw[[path]],old$inputs_sha256[[path]]))stop("Prior raw source differs: ",path)
for(path in c(resolve(cfg$sample_info_file),resolve(cfg$input$mzml_manifest)))if(!identical(sha(path),old$inputs_sha256[[path]]))stop("Prior sample metadata differs")
out<-file.path(root,"work")
dir.create(out,recursive=TRUE,showWarnings=FALSE)
manifest_path<-file.path(out,"centwave_obiwarp_cache.json")
if(file.exists(manifest_path))stop("Refuse overwrite existing cache provenance")
# Freeze the source receipt and executed code before a future run can replace them.
proof<-file.path(source_result,"01_audit/provenance")
dir.create(proof,recursive=TRUE,showWarnings=FALSE)
receipt_copy<-file.path(proof,"cache_source_producer.json")
if(file.exists(receipt_copy))stop("Refuse source receipt overwrite")
file.copy(file.path(source_result,"01_audit/producer.json"),receipt_copy)
source_files<-list(list(path=substring(receipt_copy,nchar(root)+2L),sha256=sha(receipt_copy)))
for(path in names(old$code_sha256)) {
  if(!identical(sha(path),old$code_sha256[[path]]))stop("Executed source differs: ",path)
  dest<-file.path(proof,paste0("cache_source_",basename(path)))
  if(file.exists(dest))stop("Refuse source overwrite")
  file.copy(path,dest)
  source_files[[length(source_files)+1L]]<-list(path=substring(dest,nchar(root)+2L),sha256=sha(dest))
}
objects<-list()
for(pol in unique(fmap$polarity)) {
  sub<-fmap[fmap$polarity==pol,,drop=FALSE]
  rel<-paste0("02_peak_table/xcms_",pol,".rds")
  source<-file.path(root,"work",rel)
  if(!identical(sha(source),old$work_output_sha256[[rel]]))stop("Source object is not exact prior output")
  x<-readRDS(source)
  if(!identical(as.character(MsExperiment::sampleData(x)$sample_name),sub$sample)||!identical(as.character(fileNames(x)),unname(vapply(sub$file,resolve,character(1)))))stop("Source object sample/file order mismatch")
  original<-chromPeaks(x)[!chromPeakData(x)$is_filled,,drop=FALSE];rt<-adjustedRtime(x)
  if(!length(rt)||any(!is.finite(rt)))stop("Missing or invalid aligned RT")
  y<-dropFilledChromPeaks(x)
  y<-dropFeatureDefinitions(y,keepAdjustedRtime=TRUE)
  stopifnot(identical(original,chromPeaks(y)),identical(rt,adjustedRtime(y)),!hasFeatures(y),!any(chromPeakData(y)$is_filled))
  hist<-processHistory(y);params<-lapply(hist,processParam)
  classes<-vapply(params,function(z)class(z)[1],character(1))
  if(!identical(classes,c("CentWaveParam","ObiwarpParam")))stop("Unexpected preprocessing history")
  dest<-file.path(out,paste0("centwave_obiwarp_",pol,".rds"));if(file.exists(dest))stop("Refuse cache overwrite")
  saveRDS(y,dest)
  objects[[pol]]<-list(file=substring(dest,nchar(root)+2L),sha256=sha(dest),samples=as.list(sub$sample),
    source_xcms_sha256=sha(source),source_xcms_producer_key=rel,n_centwave_peaks=nrow(original),
    centwave_parameter_sha256=digest::digest(params[[1]],algo="sha256"),rt_parameter_sha256=digest::digest(params[[2]],algo="sha256"),
    centwave_peak_sha256=digest::digest(original,algo="sha256"),adjusted_rt_sha256=digest::digest(rt,algo="sha256"),
    preserved_original_peaks_identical=TRUE,preserved_adjusted_rt_identical=TRUE,
    source_process_history=lapply(hist,function(z)list(type=processType(z),description=paste(capture.output(show(z)),collapse="\n"))))
  cat(pol,nrow(original),"original peaks; adjusted RT identical; old groups/fills removed\n")
}
script<-normalizePath(sub("^--file=","",grep("^--file=",commandArgs(FALSE),value=TRUE)[1]),mustWork=TRUE)
rec<-list(status="VERIFIED_CENTWAVE_OBIWARP_CACHE",command=commandArgs(),created_at=format(Sys.time(),tz="UTC",usetz=TRUE),
  xcms_version=as.character(packageVersion("xcms")),source_producer_input_signature=old$input_signature,
  source_producer_sha256=sha(file.path(source_result,"01_audit/producer.json")),source_executed_code=old$code_sha256,
  sources=c(source_files,list(list(path=substring(script,nchar(root)+2L),sha256=sha(script)))),
  sample_info_sha256=sha(resolve(cfg$sample_info_file)),mzml_manifest_sha256=sha(resolve(cfg$input$mzml_manifest)),raw_files=raw,objects=objects,
  reused_steps=c("CentWave original peaks","Obiwarp adjusted retention times"),
  removed_steps=c("filled chromatographic peaks","wide mass-group definitions"),new_required_steps=c("mass-aware grouping","fillChromPeaks","medret featureValues","all downstream statistics"))
jsonlite::write_json(rec,manifest_path,pretty=TRUE,auto_unbox=TRUE)
cat("PASS",manifest_path,"\n")
