#!/usr/bin/env Rscript

# XCMS density uses half-overlapping bins; the ppm term adds to binSize.
metabo_mass_group_audit <- function(peaks, definitions, bin_size, ppm) {
  if (!is.finite(bin_size) || bin_size <= 0 || !is.finite(ppm) || ppm <= 0)
    stop("Mass-aware grouping needs positive group_bin_size and group_ppm")
  q <- 1 + ppm / 2e6
  member <- lapply(definitions$peakidx, function(idx) peaks[idx, , drop=FALSE])
  lo <- vapply(member, function(p) min(p[, "mz"]), numeric(1))
  hi <- vapply(member, function(p) max(p[, "mz"]), numeric(1))
  # Conservative local bound: a window beginning no later than its first member.
  bound <- lo * (q*q - 1) + (bin_size/2) * q * (q+1)
  span <- hi-lo
  pass <- span <= bound + 1e-9
  if (!all(pass)) stop("Mass-bin contract failed for ",sum(!pass)," feature groups")
  data.frame(member_mz_min=lo, member_mz_max=hi, centroid_span_da=span,
    centroid_span_ppm=span/definitions$mzmed*1e6, allowed_span_da=bound,
    group_bin_size_da=bin_size, group_ppm=ppm, mass_bin_pass=pass,
    member_peaks=vapply(member,nrow,integer(1)),
    max_peaks_per_sample=vapply(member,function(p) max(tabulate(as.integer(p[,"sample"]))),integer(1)))
}

metabo_run <- function(opts) {
  required <- c("yaml", "readr", "dplyr", "tidyr", "ggplot2", "pheatmap", "ggrepel", "knitr", "tibble", "scales", "limma", "MsExperiment")
  missing <- required[!vapply(required, requireNamespace, logical(1), quietly = TRUE)]
  if (length(missing)) stop("Missing R packages: ", paste(missing, collapse = ", "), call. = FALSE)

  suppressPackageStartupMessages({
    library(dplyr)
    library(tidyr)
    library(ggplot2)
  })

  `%||%` <- function(x, y) if (is.null(x) || length(x) == 0 || is.na(x)[1]) y else x
  root_dir <- normalizePath(opts$root_dir, winslash = "/", mustWork = TRUE)
  config_file <- normalizePath(opts$config_file, winslash = "/", mustWork = TRUE)
  cfg <- yaml::read_yaml(config_file)
  plots_only <- identical(opts$module, "plots-only")
  source(file.path(root_dir, "R", "figure_style.R"), local = TRUE)
  safe <- function(x) gsub("_+", "_", gsub("[^A-Za-z0-9_.+-]+", "_", x))
  num <- function(x, default = NA_real_) {
    y <- suppressWarnings(as.numeric(x))
    ifelse(is.na(y), default, y)
  }
  bool <- function(x, default = FALSE) {
    if (is.null(x) || length(x) == 0 || is.na(x)[1]) return(default)
    tolower(as.character(x)[1]) %in% c("1", "true", "yes", "on")
  }
  cfg_get <- function(path, default = NULL) {
    out <- cfg
    for (part in strsplit(path, ".", fixed = TRUE)[[1]]) {
      if (is.null(out[[part]])) return(default)
      out <- out[[part]]
    }
    out
  }
  resolve_path <- function(path) {
    if (is.null(path) || !nzchar(as.character(path))) return("")
    path <- as.character(path)[1]
    if (grepl("^/", path)) normalizePath(path, winslash = "/", mustWork = FALSE)
    else normalizePath(file.path(root_dir, path), winslash = "/", mustWork = FALSE)
  }
  ensure_dir <- function(...) {
    for (d in unlist(list(...), use.names = FALSE)) dir.create(d, recursive = TRUE, showWarnings = FALSE)
  }
  write_csv2 <- function(x, path) {
    if (plots_only && file.exists(path)) return(invisible(path))
    ensure_dir(dirname(path))
    readr::write_csv(as.data.frame(x), path, na = "NA")
  }
  write_tsv2 <- function(x, path) {
    ensure_dir(dirname(path))
    readr::write_tsv(as.data.frame(x), path, na = "NA")
  }
  write_matrix <- function(x, path, id = "feature_id") {
    out <- data.frame(setNames(list(rownames(x)), id), x, check.names = FALSE)
    write_csv2(out, path)
  }
  save_plot <- function(plot, base, width = 7, height = 5) {
    plot <- plot + theme_classic(base_size = 8, base_family = pfos_figure_style$family) +
      theme(plot.title = element_blank(), strip.text = element_text(size = 7))
    pfos_save(plot, paste0(base, ".pdf"), height_mm = max(height, 4) * 25.4)
  }
  save_heatmap <- function(mat, base, height, scale_kind = "row_z", ...) {
    extra <- list(...)
    if (!is.null(extra$annotation_colors)) for (field in names(extra$annotation_colors)) {
      observed <- unique(c(as.character(extra$annotation_col[[field]]), as.character(extra$annotation_row[[field]])))
      extra$annotation_colors[[field]] <- extra$annotation_colors[[field]][names(extra$annotation_colors[[field]]) %in% observed]
    }
    limit <- if (scale_kind == "correlation") 1 else pfos_profile$scales$row_zscore[[2]]
    if (!is.finite(limit) || limit == 0) limit <- 1
    breaks <- seq(-limit, limit, length.out = 101)
    draw <- function() {
      hm <- do.call(pheatmap::pheatmap, c(list(mat = mat, silent = TRUE, fontsize = 8,
        fontsize_row = 7, fontsize_col = 7, fontfamily = pfos_figure_style$family,
        color = grDevices::colorRampPalette(pfos_figure_style$diverging)(100), breaks = breaks,
        na_col = pfos_profile$scales$missing_color), extra))
      hm$gtable$widths[3] <- hm$gtable$widths[3] - grid::unit(12, "pt")
      grid::grid.newpage(); grid::grid.draw(hm$gtable)
    }
    pfos_save(draw, paste0(base, ".pdf"), height_mm = height * 25.4)
  }
  write_matrix_txt <- function(x, path) {
    ensure_dir(dirname(path))
    utils::write.table(x, path, sep = "\t", quote = FALSE, col.names = NA)
  }

  result_dir <- if (!is.null(opts$result_dir) && nzchar(opts$result_dir)) resolve_path(opts$result_dir) else resolve_path(cfg_get("result_dir", "result"))
  work_dir <- resolve_path(opts$work_dir %||% "work")
  dirs <- list(
    audit = file.path(result_dir, "01_audit", "tables"),
    peak = file.path(result_dir, "02_peak_table", "tables"),
    qc = file.path(result_dir, "03_qc", "tables"),
    stat = file.path(result_dir, "04_statistics", "tables"),
    annotation = file.path(result_dir, "05_annotation", "tables"),
    pathway = file.path(result_dir, "06_pathway", "tables"),
    plot = file.path(result_dir, "03_qc", "plots"),
    audit_logs = file.path(work_dir, "logs"),
    annotation_logs = file.path(work_dir, "logs"),
    stat_logs = file.path(work_dir, "logs"),
    pathway_logs = file.path(work_dir, "logs"),
    qc_objects = file.path(work_dir, "03_qc"),
    peak_objects = file.path(work_dir, "02_peak_table")
  )
  ensure_dir(unlist(dirs, use.names = FALSE))

  raw_dir <- resolve_path(cfg_get("raw_dir", "01rawdata"))
  sample_info_file <- resolve_path(cfg_get("sample_info_file", "01rawdata/sample_info.tsv"))
  mzml_dir <- resolve_path(cfg_get("mzml_dir", "02mzML"))
  peak_dir <- resolve_path(cfg_get("peak_dir", "02peak_tables"))
  case_group <- as.character(cfg_get("case_group", "PFOS"))
  control_group <- as.character(cfg_get("control_group", "WT"))
  qc_group <- as.character(cfg_get("qc_group", "QC"))
  comparison_prefix <- paste0(safe(case_group), "_vs_", safe(control_group))
  direction_case <- paste0("up_in_", safe(case_group))
  direction_control <- paste0("up_in_", safe(control_group))
  palette <- c(setNames(pfos_palette("group")[["WT"]], control_group), setNames(pfos_palette("group")[["PFOS"]], case_group), setNames(pfos_palette("accent")[["green"]], qc_group), Unknown = pfos_palette("de")[["ns"]], not_sig = pfos_palette("de")[["ns"]])
  group_palette <- function(x) {
    z <- palette[as.character(x)]
    z[is.na(z)] <- pfos_palette("de")[["ns"]]
    unname(z)
  }
  direction_palette <- c(setNames(pfos_palette("de")[["up"]], direction_case), setNames(pfos_palette("de")[["down"]], direction_control), not_sig = pfos_palette("de")[["ns"]], exploratory = pfos_palette("accent")[["warm"]], robust = pfos_palette("accent")[["green"]])

  get_opt <- function(name, path, default) {
    if (!is.null(opts[[name]]) && length(opts[[name]]) && !is.na(opts[[name]])) return(opts[[name]])
    cfg_get(path, default)
  }
  qc_role <- as.character(get_opt("qc_role", "pipeline.default_qc_role", "unverified"))
  qc_filter <- as.character(get_opt("qc_filter", "pipeline.default_qc_filter", "off"))
  drift_correction <- as.character(get_opt("drift_correction", "pipeline.default_drift_correction", "none"))
  normalization <- as.character(get_opt("normalization", "pipeline.default_normalization", "median"))
  run_order_adjustment <- as.character(get_opt("run_order_adjustment", "pipeline.default_run_order_adjustment", "off"))
  significance <- as.character(get_opt("significance", "pipeline.default_significance", "dual"))
  company_comparison <- as.character(get_opt("company_comparison", "pipeline.default_company_comparison", "on"))
  detection_cutoff <- num(get_opt("detection_rate", "filter.min_group_detection_rate", 0.8), 0.8)
  qc_rsd_cutoff <- num(get_opt("qc_rsd_cutoff", "filter.qc_rsd_cutoff", 0.3), 0.3)
  fc_cutoff <- num(get_opt("fc_cutoff", "filter.fold_change_cutoff", 1.5), 1.5)
  p_cutoff <- num(get_opt("p_cutoff", "filter.p_cutoff", 0.05), 0.05)
  fdr_cutoff <- num(get_opt("fdr_cutoff", "filter.fdr_cutoff", 0.05), 0.05)
  if (!qc_role %in% c("unverified", "pooled")) stop("qc-role must be unverified or pooled", call. = FALSE)
  if (!qc_filter %in% c("off", "rsd")) stop("qc-filter must be off or rsd", call. = FALSE)
  if (!drift_correction %in% c("none", "linear")) stop("drift-correction must be none or linear", call. = FALSE)
  if (!normalization %in% c("median", "pqn", "none")) stop("normalization must be median, pqn, or none", call. = FALSE)
  if (!run_order_adjustment %in% c("off", "on")) stop("run-order-adjustment must be off or on", call. = FALSE)
  if (!significance %in% c("dual", "fdr", "nominal")) stop("significance must be dual, fdr, or nominal", call. = FALSE)
  if (!company_comparison %in% c("off", "on")) stop("company-comparison must be off or on", call. = FALSE)
  if (qc_filter == "rsd" && qc_role != "pooled") stop("qc-filter=rsd requires qc-role=pooled", call. = FALSE)
  if (drift_correction == "linear" && qc_role != "pooled") stop("drift-correction=linear requires qc-role=pooled", call. = FALSE)

  # 样本标识完全来自输入表，不能根据名称改变组别或删除字符。
  clean_sample <- function(x) as.character(x)
  read_sample_info <- function(samples = character()) {
    info <- readr::read_tsv(sample_info_file, show_col_types = FALSE, progress = FALSE)
    if ("include" %in% names(info)) info <- info[tolower(as.character(info$include)) %in% c("1","true","yes"), , drop=FALSE]
    if (length(samples)) {
      if (!setequal(samples, info$sample)) stop("峰表样本与样本表不一致")
      info <- info[match(samples, info$sample), , drop=FALSE]
    }
    info
  }
  read_mzml_manifest <- function() {
    m <- readr::read_tsv(resolve_path(cfg_get("input.mzml_manifest")), show_col_types=FALSE)
    m$file <- vapply(m$file, resolve_path, character(1))
    m
  }
  inventory <- function() {
    info <- read_sample_info()
    mz <- if (cfg_get("input.mode") == "mzml") read_mzml_manifest() else data.frame(file=character(), sample=character(), polarity=character())

    if (!"run_order" %in% names(mz)) mz$run_order <- rep(NA_real_,nrow(mz))
    raw_files <- if (dir.exists(raw_dir)) list.files(raw_dir,"[.]wiff$",recursive=TRUE,full.names=TRUE,ignore.case=TRUE) else character()
    raw_df <- data.frame(raw_file=raw_files)
    write_csv2(mz, file.path(dirs$audit,"mzml_manifest.csv"))
    write_tsv2(info, file.path(dirs$audit,"sample_info_used.tsv"))
    write_csv2(data.frame(metric=c("wiff_files","mzml_files","samples",case_group,control_group,qc_group), value=c(nrow(raw_df),nrow(mz),nrow(info),sum(info$group==case_group),sum(info$group==control_group),sum(info$group==qc_group))), file.path(dirs$audit,"inventory_summary.csv"))
    list(raw=raw_df,mzml=mz,samples=info)
  }
  tool_audit <- function() {
    message("[audit] checking packages")
    packages <- c("yaml", "readr", "dplyr", "ggplot2", "pheatmap", "ggrepel", "limma", "xcms", "MsExperiment", "BiocParallel")
    pkg_version <- vapply(packages, function(p) {
      d <- suppressWarnings(utils::packageDescription(p, fields = "Version"))
      if (is.null(d) || is.na(d)) "" else as.character(d)
    }, character(1))
    pkg <- data.frame(tool = packages, available = nzchar(pkg_version), version = pkg_version)
    bins <- data.frame(tool = c("Rscript", "singularity", "msconvert"), path = c(Sys.which("Rscript"), Sys.which("singularity"), Sys.which(as.character(cfg_get("msconvert_cmd", "msconvert")))))
    write_tsv2(pkg, file.path(dirs$audit, "software_versions.tsv"))
    write_tsv2(bins, file.path(dirs$audit, "external_tools.tsv"))
    writeLines(capture.output(sessionInfo()), file.path(dirs$audit_logs, "R_sessionInfo.txt"))
    message("[audit] package check complete")
    invisible(pkg)
  }
  effective_config <- function() {
    message("[audit] writing effective config")
    vals <- data.frame(parameter = c("config_file", "result_dir", "qc_role", "qc_filter", "qc_rsd_cutoff", "drift_correction", "normalization", "run_order_adjustment", "significance", "company_comparison", "detection_cutoff", "fc_cutoff", "p_cutoff", "fdr_cutoff", "case_group", "control_group", "qc_group"), value = c(config_file, result_dir, qc_role, qc_filter, qc_rsd_cutoff, drift_correction, normalization, run_order_adjustment, significance, company_comparison, detection_cutoff, fc_cutoff, p_cutoff, fdr_cutoff, case_group, control_group, qc_group))
    write_tsv2(vals, file.path(dirs$audit, "effective_config.tsv"))
    yaml::write_yaml(as.list(setNames(as.character(vals$value), vals$parameter)), file.path(dirs$audit_logs, "effective_config.yml"))
    message("[audit] effective config complete")
  }
  manifest <- function(paths) {
    message("[audit] building input manifest")
    paths <- unique(paths[file.exists(paths)])
    if (!length(paths)) return(invisible(NULL))
    sizes <- file.info(paths)$size
    sha <- vapply(seq_along(paths), function(i) {
      value <- tryCatch(system2("sha256sum", c("--", shQuote(paths[i])), stdout = TRUE, stderr = FALSE), error = function(e) character())
      if (length(value) != 1L || !nzchar(value)) "unavailable" else sub("  .*", "", value)
    }, character(1))
    write_tsv2(data.frame(path = paths, sha256 = sha, size_bytes = sizes, modified = file.info(paths)$mtime), file.path(dirs$audit, "input_manifest.tsv"))
    message("[audit] input manifest complete")
  }

  run_xcms_modern <- function() {
    if (!requireNamespace("xcms", quietly = TRUE) || !requireNamespace("BiocParallel", quietly = TRUE)) stop("XCMS and BiocParallel are required to regenerate the peak table from mzML.", call. = FALSE)
    fmap <- read_mzml_manifest()
    if (!nrow(fmap)) stop("Empty mzML manifest")
    write_csv2(fmap, file.path(dirs$peak, "mzml_file_map.csv"))
    xcfg <- cfg_get("xcms", list())
    getx <- function(n, d) xcfg[[n]] %||% d
    workers <- as.integer(opts$threads %||% getx("workers", 4))
    if (workers > 1 && .Platform$OS.type != "windows") BiocParallel::register(BiocParallel::MulticoreParam(workers = workers)) else BiocParallel::register(BiocParallel::SerialParam())
    cache_path <- cfg_get("input.xcms_cache_manifest", "")
    cache <- if (nzchar(cache_path)) jsonlite::read_json(resolve_path(cache_path), simplifyVector=FALSE) else NULL
    if (!is.null(cache) && (!identical(cache$status,"VERIFIED_CENTWAVE_OBIWARP_CACHE") || !identical(cache$xcms_version,as.character(utils::packageVersion("xcms"))))) stop("Unverified XCMS cache or different XCMS version")
    tables <- list()
    histories <- list()
    for (pol in unique(fmap$polarity)) {
      sub <- fmap[fmap$polarity == pol, , drop = FALSE]
      chunk_size <- min(as.integer(getx("chunk_size",workers)),nrow(sub))
      message("[xcms] processing ", pol, " (", nrow(sub), " files; workers=",workers,"; chunk_size=",chunk_size,")")
      if (anyDuplicated(sub$sample)) stop("Duplicated sample names in ", pol, call. = FALSE)
      pd <- data.frame(sample_name = sub$sample, sample_group = read_sample_info(sub$sample)$group, stringsAsFactors = FALSE, row.names = basename(sub$file))
      cwp <- xcms::CentWaveParam(ppm = num(getx("ppm", 15), 15), peakwidth = as.numeric(unlist(getx("peakwidth", c(5, 40)))), snthresh = num(getx("snthresh", 10), 10), prefilter = as.numeric(unlist(getx("prefilter", c(3, 100)))), mzdiff = num(getx("mzdiff", -0.001), -0.001))
      if (is.null(cache)) {
        xe <- MsExperiment::readMsExperiment(spectraFiles = sub$file, sampleData = pd)
      } else {
        entry <- cache$objects[[pol]]
        if (is.null(entry) || !identical(unlist(entry$samples),sub$sample)) stop("Cached sample order mismatch: ",pol)
        if (!identical(entry$centwave_parameter_sha256,digest::digest(cwp,algo="sha256")) ||
            !identical(entry$rt_parameter_sha256,digest::digest(xcms::ObiwarpParam(),algo="sha256")) ||
            !identical(getx("retention_correction","obiwarp"),"obiwarp")) stop("Cached peak/RT parameters differ")
        xe <- readRDS(resolve_path(entry$file))
        if (!inherits(xe,"XcmsExperiment") || xcms::hasFeatures(xe) || any(xcms::chromPeakData(xe)$is_filled) ||
            !identical(digest::digest(xcms::chromPeaks(xe),algo="sha256"),entry$centwave_peak_sha256) ||
            !identical(digest::digest(xcms::adjustedRtime(xe),algo="sha256"),entry$adjusted_rt_sha256) ||
            !identical(as.character(MsExperiment::sampleData(xe)$sample_name),sub$sample) ||
            !identical(as.character(xcms::fileNames(xe)),unname(sub$file))) stop("Cached centWave/RT object integrity failed")
        message("[xcms] reused verified centWave peaks + Obiwarp RT for ",pol,"; peak detection/RT correction not rerun")
      }
      hdr <- Spectra::spectraData(MsExperiment::spectra(xe), columns=c("msLevel","rtime","totIonCurrent","basePeakIntensity","dataOrigin"))
      hd <- as.data.frame(hdr); hd$sample <- sub$sample[match(hd$dataOrigin,sub$file)]; hd$polarity <- pol
      write_csv2(hd,file.path(dirs$peak,paste0("raw_chromatogram_",pol,".csv")))
      counts <- hd |> group_by(sample,polarity) |> summarise(ms1_spectra=sum(msLevel==1L),ms2_spectra=sum(msLevel==2L),.groups="drop")
      write_csv2(counts,file.path(dirs$peak,paste0("spectra_summary_",pol,".csv")))
      if (is.null(cache)) {
        xe <- xcms::findChromPeaks(xe, param = cwp, msLevel = 1L, chunkSize = chunk_size, BPPARAM = BiocParallel::bpparam())
        if (nrow(sub) > 1 && !identical(getx("retention_correction", "obiwarp"), "none")) xe <- xcms::adjustRtime(xe, param = xcms::ObiwarpParam(),chunkSize=chunk_size,BPPARAM=BiocParallel::bpparam())
      }
      bin_size <- num(getx("group_bin_size",0.001),0.001); group_ppm <- num(getx("group_ppm",15),15)
      if (bin_size <= 0 || group_ppm <= 0) stop("group_bin_size and group_ppm must be positive")
      pdp <- xcms::PeakDensityParam(sampleGroups = pd$sample_group, minFraction = num(getx("group_min_fraction", 0.5), 0.5), bw = num(getx("group_bw", 5), 5), binSize=bin_size, ppm=group_ppm)
      xe <- xcms::groupChromPeaks(xe, param = pdp)
      detected <- xcms::featureValues(xe, value = "into", filled = FALSE, method = "medret")
      defs <- as.data.frame(xcms::featureDefinitions(xe), stringsAsFactors = FALSE)
      mass_audit <- metabo_mass_group_audit(xcms::chromPeaks(xe), defs, bin_size, group_ppm)
      detected_index <- xcms::featureValues(xe, value="index", filled=FALSE, method="medret")
      xe <- xcms::fillChromPeaks(xe, param = xcms::ChromPeakAreaParam(),chunkSize=chunk_size,BPPARAM=BiocParallel::bpparam())
      filled <- xcms::featureValues(xe, value = "into", filled = TRUE, method = "medret")
      if (is.null(dim(detected)) || !nrow(defs)) stop("No XCMS features detected for ", pol, call. = FALSE)
      colnames(detected) <- sub$sample; colnames(filled) <- sub$sample
      mz <- num(defs$mzmed, NA_real_); rt <- num(defs$rtmed, NA_real_)
      ids <- sprintf("%s_F%06d_M%.6f_T%.3f", pol, seq_along(mz), mz, rt)
      rownames(detected) <- ids; rownames(filled) <- ids
      mass_audit$feature_id <- ids; mass_audit$polarity <- pol
      write_csv2(mass_audit,file.path(dirs$peak,paste0("feature_mass_group_audit_",pol,".csv")))
      filled_index <- xcms::featureValues(xe, value="index", filled=TRUE, method="medret")
      pks <- xcms::chromPeaks(xe)
      if (!isTRUE(all.equal(unname(filled),matrix(pks[filled_index,"into"],nrow(filled)),check.attributes=FALSE))) stop("medret abundance/index mismatch")
      selected <- data.frame(feature_id=rep(ids,ncol(filled)),sample=rep(sub$sample,each=length(ids)),polarity=pol,
        detected_peak_index=as.vector(detected_index),filled_peak_index=as.vector(filled_index),
        selected_peak_id=rownames(pks)[as.vector(filled_index)],selected_mz=pks[as.vector(filled_index),"mz"],
        selected_rt=pks[as.vector(filled_index),"rt"],selected_area=as.vector(filled),
        selected_is_filled=xcms::chromPeakData(xe)$is_filled[as.vector(filled_index)],method="medret")
      write_csv2(selected,file.path(dirs$peak,paste0("feature_selected_peaks_",pol,".csv")))
      defs_out <- data.frame(feature_id = ids, mz = mz, rt = rt, polarity = pol, stringsAsFactors = FALSE)
      def_full <- defs; def_full$peakidx <- vapply(def_full$peakidx,paste,collapse=";",FUN.VALUE=character(1)); def_full$feature_id <- ids
      write_csv2(def_full,file.path(dirs$peak,paste0("feature_definitions_",pol,".csv")))
      adj <- xcms::adjustedRtime(xe); raw_rt <- xcms::rtime(xe,adjusted=FALSE)
      rt_out <- data.frame(sample=hd$sample,polarity=pol,raw_rt=raw_rt,adjusted_rt=adj)
      write_csv2(rt_out,file.path(dirs$peak,paste0("retention_time_correction_",pol,".csv")))
      tables[[pol]] <- list(detected = detected, filled = filled, defs = defs_out)
      histories[[pol]] <- data.frame(polarity = pol, step = c(if(is.null(cache)) c("readMsExperiment", "findChromPeaks", "adjustRtime") else "reuse_verified_centwave_obiwarp_cache", "groupChromPeaks", "featureValues_medret_filled_false", "fillChromPeaks", "featureValues_medret_filled_true"), package = as.character(utils::packageVersion("xcms")), workers=workers,chunk_size=chunk_size, stringsAsFactors = FALSE)
      saveRDS(xe, file.path(dirs$peak_objects, paste0("xcms_", pol, ".rds")))
      message("[xcms] completed ", pol, " (", nrow(defs_out), " features)")
    }
    all_samples <- unique(unlist(lapply(tables, function(x) colnames(x$filled))))
    bind_assay <- function(name) {
      out <- do.call(rbind, lapply(tables, function(x) {
        m <- x[[name]]; miss <- setdiff(all_samples, colnames(m)); if (length(miss)) m <- cbind(m, matrix(NA_real_, nrow(m), length(miss), dimnames = list(rownames(m), miss))); m[, all_samples, drop = FALSE]
      }))
      out
    }
    detected <- bind_assay("detected"); filled <- bind_assay("filled"); defs <- bind_rows(lapply(tables, `[[`, "defs"))
    write_matrix(detected, file.path(dirs$peak, "abundance_matrix_detected.csv"))
    write_matrix(filled, file.path(dirs$peak, "abundance_matrix_filled.csv"))
    write_csv2(defs, file.path(dirs$peak, "feature_annotation.csv"))
    write_csv2(data.frame(defs,filled,check.names=FALSE),file.path(dirs$peak,"xcms_peak_table_combined.csv"))
    write_csv2(data.frame(source=if(is.null(cache))"modern_xcms_from_explicit_mzml" else "mass_aware_regroup_from_verified_centwave_obiwarp",detection_available=TRUE,detected_matrix_source="featureValues_medret_filled_FALSE_before_fillChromPeaks",filled_matrix_source="featureValues_medret_filled_TRUE_after_fillChromPeaks",feature_value_method="medret",group_bin_size_da=getx("group_bin_size",0.001),group_ppm=getx("group_ppm",15)),file.path(dirs$peak,"peak_source.csv"))
    write_csv2(bind_rows(lapply(unique(fmap$polarity),function(pol) readr::read_csv(file.path(dirs$peak,paste0("spectra_summary_",pol,".csv")),show_col_types=FALSE))),file.path(dirs$audit,"mzml_spectra_summary.csv"))
    write_tsv2(bind_rows(histories), file.path(dirs$peak, "process_history.tsv"))
    invisible(TRUE)
  }
  import_peak_table <- function() {
    filled <- resolve_path(cfg_get("input.filled_table"))
    detected <- resolve_path(cfg_get("input.detected_table", ""))
    annotation <- resolve_path(cfg_get("input.feature_table"))
    file.copy(filled,file.path(dirs$peak,"abundance_matrix_filled.csv"),overwrite=TRUE)
    if (nzchar(detected)) file.copy(detected,file.path(dirs$peak,"abundance_matrix_detected.csv"),overwrite=TRUE)
    file.copy(annotation,file.path(dirs$peak,"feature_annotation.csv"),overwrite=TRUE)
    write_csv2(data.frame(source="explicit_peak_table", detection_available=nzchar(detected)), file.path(dirs$peak,"peak_source.csv"))
  }
  load_peak <- function() {
    read_matrix <- function(path) {
      d <- readr::read_csv(path, show_col_types=FALSE, progress=FALSE)
      if (names(d)[1] != "feature_id" || anyDuplicated(d$feature_id)) stop("峰表需要唯一 feature_id")
      m <- as.matrix(d[,-1,drop=FALSE]); storage.mode(m) <- "numeric"; rownames(m) <- d$feature_id
      if (any(is.infinite(m)) || any(m < 0,na.rm=TRUE)) stop("峰面积必须非负，缺失使用 NA")
      m
    }
    filled <- read_matrix(file.path(dirs$peak,"abundance_matrix_filled.csv"))
    source <- readr::read_csv(file.path(dirs$peak,"peak_source.csv"),show_col_types=FALSE)
    if (!isTRUE(source$detection_available[[1]])) stop("真实detected矩阵缺失，禁止用filled替代")
    detected <- read_matrix(file.path(dirs$peak,"abundance_matrix_detected.csv"))
    if (!is.null(detected) && (!identical(dimnames(detected),dimnames(filled)))) stop("填峰前/后矩阵行列必须一致")
    ann <- readr::read_csv(file.path(dirs$peak,"feature_annotation.csv"),show_col_types=FALSE)
    if (!all(c("feature_id","mz","rt","polarity") %in% names(ann)) || anyDuplicated(ann$feature_id) || !setequal(ann$feature_id,rownames(filled))) stop("feature_table 与峰矩阵不一致")
    list(detected=detected,filled=filled,annotation=ann[match(rownames(filled),ann$feature_id),],source=source)
  }
  detection <- function(m) is.finite(m) & !is.na(m) & m > 0
  fit_linear_drift <- function(m, si) {
    q <- which(si$group == qc_group & is.finite(si$run_order))
    if (length(q) < 3) stop("Linear drift correction requires at least 3 pooled QC samples", call. = FALSE)
    out <- m
    for (i in seq_len(nrow(m))) {
      y <- log2(pmax(m[i, ], .Machine$double.xmin)); qrun <- si$run_order[q]; fit <- tryCatch(stats::lm(y[q] ~ qrun), error = function(e) NULL)
      if (!is.null(fit) && all(is.finite(stats::coef(fit)))) {
        target <- stats::median(qrun); correction <- stats::predict(fit, newdata = data.frame(qrun = si$run_order)) - stats::predict(fit, newdata = data.frame(qrun = target)); out[i, ] <- 2^(y - correction)
      }
    }
    out
  }
  preprocess <- function() {
    peak <- load_peak(); si <- read_sample_info(colnames(peak$filled))
    mz <- if (cfg_get("input.mode") == "mzml") read_mzml_manifest() else NULL
    if (!"run_order" %in% names(si)) si$run_order <- NA_real_
    if (!is.null(mz)) {
      orders <- split(mz, mz$polarity)
      if (length(unique(vapply(orders,function(z) paste(z$sample[order(z$run_order)],collapse=";"),character(1)))) != 1L) stop("POS/NEG acquisition orders differ; per-polarity design required")
      si$run_order <- orders[[1]]$run_order[match(si$sample,orders[[1]]$sample)]
      si$acquired_at <- orders[[1]]$acquired_at[match(si$sample,orders[[1]]$sample)]
    }
    si$run_order <- num(si$run_order)
    if ((drift_correction != "none" || run_order_adjustment == "on") && any(!is.finite(si$run_order))) stop("真实run_order缺失")
    si$group <- as.character(si$group)
    det <- detection(peak$detected); fill <- peak$filled; fill[!is.finite(fill) | fill <= 0] <- NA_real_
    feature <- peak$annotation
    feature$detection_rate <- rowMeans(det)
    for (g in c(case_group,control_group,qc_group)) {
      idx <- which(si$group == g)
      feature[[paste0("detected_n_",g)]] <- if (length(idx)) rowSums(det[,idx,drop=FALSE]) else 0L
      feature[[paste0("detection_rate_",g)]] <- if (length(idx)) rowMeans(det[,idx,drop=FALSE]) else NA_real_
    }
    qidx <- which(si$group == qc_group); bidx <- which(si$group %in% c(case_group,control_group))
    qc_cv <- data.frame(feature_id=rownames(fill),qc_mean=NA_real_,qc_rsd=NA_real_)
    if (length(qidx)>=2) { qc_cv$qc_mean <- rowMeans(fill[,qidx,drop=FALSE],na.rm=TRUE); qc_cv$qc_rsd <- apply(fill[,qidx,drop=FALSE],1,sd,na.rm=TRUE)/qc_cv$qc_mean }
    feature <- left_join(feature,qc_cv,by="feature_id")
    a <- feature[[paste0("detection_rate_",case_group)]] >= detection_cutoff
    b <- feature[[paste0("detection_rate_",control_group)]] >= detection_cutoff
    feature$pass_detection <- a & b
    feature$analysis_layer <- ifelse(a & b,"main_quantitative",ifelse(a | b,"detection_support","excluded_low_detection"))
    feature$pass_qc_filter <- if (qc_filter=="rsd") is.finite(feature$qc_rsd) & feature$qc_rsd<=qc_rsd_cutoff else TRUE
    feature$keep <- feature$pass_detection & feature$pass_qc_filter
    feature$filter_reason <- ifelse(feature$keep,"keep",ifelse(!feature$pass_qc_filter,"qc_rsd",feature$analysis_layer))
    feature$detection_status <- "prefill_measured"
    bpc <- apply(fill,2,max,na.rm=TRUE); bpc[!is.finite(bpc)] <- NA_real_
    sq <- data.frame(sample=si$sample,group=si$group,run_order=si$run_order,detected_features=colSums(det),missing_rate=colMeans(!det),total_signal=colSums(fill,na.rm=TRUE),tic_proxy_from_peak_area=colSums(fill,na.rm=TRUE),bpc_proxy_from_peak_area=bpc)
    write_csv2(feature,file.path(dirs$qc,"feature_filter_decision.csv")); write_csv2(sq,file.path(dirs$qc,"sample_qc_summary.csv")); write_csv2(qc_cv,file.path(dirs$qc,"qc_rsd_summary.csv"))
    write_csv2(feature[feature$analysis_layer=="detection_support",],file.path(dirs$stat,"detection_support_features.csv"))
    fill <- fill[feature$feature_id[feature$keep],,drop=FALSE]
    if (!nrow(fill)) stop("无同时达到两组真实detected阈值的特征")
    if (drift_correction=="linear") fill <- fit_linear_drift(fill,si)
    norm <- fill; unfilled <- peak$detected[rownames(fill),,drop=FALSE]; unfilled[!is.finite(unfilled) | unfilled<=0] <- NA_real_
    factors <- list()
    for (pol in unique(feature$polarity)) {
      ids <- intersect(feature$feature_id[feature$polarity==pol],rownames(fill)); if (!length(ids)) next
      x <- fill[ids,,drop=FALSE]
      fac <- if (normalization=="median") {
        med <- apply(x,2,median,na.rm=TRUE); med / median(med[bidx],na.rm=TRUE)
      } else if (normalization=="pqn") {
        ref <- apply(x[,bidx,drop=FALSE],1,median,na.rm=TRUE); med <- apply(sweep(x,1,ref,"/"),2,median,na.rm=TRUE); med/median(med[bidx],na.rm=TRUE)
      } else rep(1,ncol(x))
      if (any(!is.finite(fac) | fac<=0)) stop("归一化因子无效，不允许静默替换")
      norm[ids,] <- sweep(x,2,fac,"/"); unfilled[ids,] <- sweep(unfilled[ids,,drop=FALSE],2,fac,"/")
      factors[[pol]] <- data.frame(sample=colnames(x),polarity=pol,normalization_factor=fac,method=normalization,reference_samples=paste(si$sample[bidx],collapse=";"),reference_scope="retained_main_features_and_biological_samples_only")
    }
    factors <- bind_rows(factors); log2m <- log2(norm); log2u <- log2(unfilled)
    centered <- sweep(log2m,1,rowMeans(log2m,na.rm=TRUE),"-"); sdv <- apply(centered,1,sd,na.rm=TRUE); sdv[!is.finite(sdv)|sdv==0]<-1; scaled<-sweep(centered,1,sdv,"/")
    rla <- data.frame(sample=colnames(log2m),median_rla=apply(centered,2,median,na.rm=TRUE),iqr_rla=apply(centered,2,IQR,na.rm=TRUE),mean_abs_rla=colMeans(abs(centered),na.rm=TRUE)) |> left_join(sq |> select(sample,group,run_order),by="sample")
    signal <- sq |> select(sample,group,run_order,tic_proxy_from_peak_area,bpc_proxy_from_peak_area) |> mutate(source="peak-area proxy; raw TIC/BPC separately saved in 02_peak_table")
    spectra_file <- file.path(dirs$audit,"mzml_spectra_summary.csv")
    spectra <- if(file.exists(spectra_file)) readr::read_csv(spectra_file,show_col_types=FALSE) |> group_by(sample) |> summarise(ms1_spectra=sum(ms1_spectra),ms2_spectra=sum(ms2_spectra),.groups="drop") else data.frame(sample=si$sample,ms1_spectra=NA,ms2_spectra=NA)
    rt <- data.frame(polarity=unique(feature$polarity),retention_correction=cfg_get("xcms.retention_correction","obiwarp"),status=if(cfg_get("input.mode")=="mzml") "executed_and_saved" else "not_run_external_peak_table")
    dratio <- if(length(qidx)>=2) apply(log2m[,qidx,drop=FALSE],1,sd,na.rm=TRUE)/apply(log2m[,bidx,drop=FALSE],1,sd,na.rm=TRUE) else rep(NA_real_,nrow(log2m))
    write_csv2(factors |> left_join(sq,by="sample"),file.path(dirs$qc,"normalization_factors.csv")); write_csv2(signal,file.path(dirs$qc,"sample_signal_summary.csv")); write_csv2(rla,file.path(dirs$qc,"rla_summary.csv")); write_csv2(spectra,file.path(dirs$qc,"spectra_summary.csv")); write_csv2(rt,file.path(dirs$qc,"rt_correction_summary.csv"))
    write_matrix(fill,file.path(dirs$qc,"matrix_filled_filtered.csv")); write_matrix(norm,file.path(dirs$qc,"matrix_normalized.csv")); write_matrix(log2m,file.path(dirs$qc,"matrix_log2.csv")); write_matrix(log2u,file.path(dirs$qc,"matrix_log2_unfilled.csv")); write_matrix(scaled,file.path(dirs$qc,"matrix_scaled.csv")); write_csv2(data.frame(feature_id=rownames(log2m),d_ratio=dratio),file.path(dirs$qc,"d_ratio_summary.csv")); write_tsv2(si,file.path(dirs$qc,"sample_info_used.tsv"))
    long <- as.data.frame(log2m,check.names=FALSE) |> tibble::rownames_to_column("feature_id") |> pivot_longer(-feature_id,names_to="sample",values_to="log2_intensity") |> left_join(si,by="sample")
    write_csv2(long,file.path(dirs$qc,"analysis_matrix_long.csv"))
    saveRDS(list(raw_detected=peak$detected,filled=peak$filled,filtered=fill,norm=norm,log2=log2m,log2_unfilled=log2u,scaled=scaled,annotation=peak$annotation,feature_qc=feature,qc_cv=qc_cv,d_ratio=dratio,sample_qc=sq,signal_summary=signal,rla_summary=rla,spectra_summary=spectra,rt_summary=rt,sample_info=si,source=peak$source,normalization_factors=factors),file.path(dirs$qc_objects,"processed_data.rds"))
    invisible(TRUE)
  }

  plot_qc <- function() {
    dirs$plot <- file.path(result_dir, "03_qc", "plots")
    p <- readRDS(file.path(dirs$qc_objects, "processed_data.rds")); sq <- p$sample_qc
    p1 <- ggplot(sq |> arrange(run_order), aes(run_order, total_signal, color = group, label = sample)) + geom_line(aes(group = 1), color = "grey75", linewidth = .35) + geom_point(size = 2.5) + ggrepel::geom_text_repel(size = 2.8, max.overlaps = 30, show.legend = FALSE) + theme_classic(base_size = 10) + scale_color_manual(values = palette) + labs(x = "Acquisition order", y = "Total peak area", color = NULL)
    save_plot(p1, file.path(dirs$plot, "sample_run_order_total_signal"), 7.2, 4.8)
    long <- as.data.frame(p$log2, check.names = FALSE) |> tibble::rownames_to_column("feature_id") |> pivot_longer(-feature_id, names_to = "sample", values_to = "log2_intensity") |> left_join(p$sample_info, by = "sample")
    p2 <- ggplot(long, aes(sample, log2_intensity, fill = group)) + geom_boxplot(outlier.size = .2, linewidth = .2) + theme_classic(base_size = 9) + theme(axis.text.x = element_text(angle = 45, hjust = 1)) + scale_fill_manual(values = palette) + labs(x = NULL, y = "log2 normalized intensity", fill = NULL)
    save_plot(p2, file.path(dirs$plot, "sample_log2_intensity_boxplot"), 8, 4.8)
    p3 <- ggplot(p$qc_cv, aes(qc_rsd)) + geom_histogram(bins = 40, fill = "#8DE5A1", color = "white") + geom_vline(xintercept = qc_rsd_cutoff, linetype = 2, color = "#5C6B73") + theme_classic(base_size = 10) + labs(x = "QC RSD", y = "Feature count")
    save_plot(p3, file.path(dirs$plot, "qc_rsd_distribution"), 6, 4)
    write_csv2(sq, file.path(dirs$qc, "sample_qc_summary.csv"))
    rla <- p$rla_summary; if (!is.null(rla) && nrow(rla)) { prla <- ggplot(rla, aes(run_order, median_rla, color = group, label = sample)) + geom_hline(yintercept = 0, linetype = 2, color = "grey70") + geom_line(aes(group = 1), color = "grey75", linewidth = .35) + geom_point(size = 2.5) + ggrepel::geom_text_repel(size = 2.8, max.overlaps = 30, show.legend = FALSE) + theme_classic(base_size = 10) + scale_color_manual(values = palette) + labs(x = "Acquisition order", y = "Median RLA", color = NULL); save_plot(prla, file.path(dirs$plot, "sample_rla_summary"), 7.2, 4.8) }
    for (pol in c("POS", "NEG")) {
      ids <- p$annotation$feature_id[p$annotation$polarity == pol]; ids <- intersect(ids, rownames(p$scaled)); if (length(ids) < 2) next
      x <- p$scaled[ids, , drop = FALSE]; keep <- apply(x, 1, function(z) all(is.finite(z)) && stats::sd(z)>0); x <- x[keep, , drop = FALSE]; if (nrow(x) < 2) next
      pc <- stats::prcomp(t(x), center = FALSE, scale. = FALSE); vr <- pc$sdev^2 / sum(pc$sdev^2); sc <- data.frame(sample = rownames(pc$x), PC1 = pc$x[, 1], PC2 = pc$x[, 2]) |> left_join(p$sample_info, by = "sample"); write_csv2(sc, file.path(dirs$qc, paste0("pca_scores_", pol, ".csv")))
      pp <- ggplot(sc, aes(PC1, PC2, color = group, label = sample)) + geom_point(size = 2.7) + ggrepel::geom_text_repel(size = 2.8, max.overlaps = 30, show.legend = FALSE) + theme_classic(base_size = 10) + scale_color_manual(values = palette) + labs(x = sprintf("PC1 (%.1f%%)", vr[1] * 100), y = sprintf("PC2 (%.1f%%)", vr[2] * 100), color = NULL, title = paste0(pol, " polarity PCA"))
      save_plot(pp, file.path(dirs$plot, paste0("pca_", pol)), 6.2, 5)
      cor_mat <- cor(p$log2[ids, , drop = FALSE], method = "spearman", use = "pairwise.complete.obs"); ann <- data.frame(group = p$sample_info$group); rownames(ann) <- p$sample_info$sample
      write_matrix(cor_mat, file.path(dirs$qc, paste0("sample_spearman_correlation_", pol, ".csv")), "sample")
      save_heatmap(cor_mat, file.path(dirs$plot, paste0("sample_spearman_correlation_", pol)), 6, scale_kind = "correlation",
        annotation_col = ann, annotation_row = ann, annotation_colors = list(group = palette), border_color = NA)
    }
    invisible(TRUE)
  }

  load_annotation_table <- function() {
    path <- resolve_path(cfg_get("annotation.table",""))
    if (!nzchar(path)) return(data.frame())
    if (!file.exists(path)) stop("Configured annotation.table is missing")
    if (grepl("[.]tsv$",path)) readr::read_tsv(path,show_col_types=FALSE) else readr::read_csv(path,show_col_types=FALSE)
  }
  annotate <- function() {
    ft <- load_peak()$annotation; id <- load_annotation_table()
    out <- ft; out$annotation_match_type <- "unmatched"; out$annotation_mz_error_ppm <- NA_real_; out$annotation_rt_error_seconds <- NA_real_; out$annotation_ambiguous <- FALSE; out$annotation_candidate_n <- 0L
    out$name <- NA_character_; out$confidence_level <- NA_character_; out$annotated <- FALSE
    if (!nrow(id)) { write_csv2(out,file.path(dirs$annotation,"annotation_full.csv")); return(invisible(TRUE)) }
    if (!all(c("mz","rt","polarity") %in% names(id)) || anyNA(id$polarity) || any(!id$polarity %in% c("POS","NEG"))) stop("Annotation needs explicit valid polarity,mz,rt")
    if (!"annotation_id" %in% names(id)) id$annotation_id <- sprintf("source_row_%06d",seq_len(nrow(id)))
    if(anyDuplicated(id$annotation_id)) stop("annotation_id must be unique")
    # All assay columns are excluded, even if supplied by the annotation vendor.
    id <- id[,setdiff(names(id),read_sample_info()$sample),drop=FALSE]
    fields <- setdiff(names(id),c("feature_id","mz","rt","polarity","annotation_id"))
    for(f in fields) out[[f]] <- NA_character_
    mz_tol <- num(cfg_get("annotation.mz_tolerance_ppm",15)); rt_tol <- num(cfg_get("annotation.rt_tolerance_seconds",2))
    id$mz <- num(id$mz); id$rt <- num(id$rt); rows <- list(); k <- 0L
    for(pol in unique(ft$polarity)) {
      pool <- which(id$polarity==pol & is.finite(id$mz)&is.finite(id$rt)); pool<-pool[order(id$mz[pool])]; if(!length(pool)) next
      for(i in which(ft$polarity==pol)) {
        lo<-findInterval(ft$mz[i]*(1-mz_tol/1e6),id$mz[pool]); hi<-findInterval(ft$mz[i]*(1+mz_tol/1e6),id$mz[pool]); if(hi<max(1L,lo)) next
        cand<-pool[seq.int(max(1L,lo),hi)]; ppm<-abs(id$mz[cand]-ft$mz[i])/ft$mz[i]*1e6; rt<-abs(id$rt[cand]-ft$rt[i]); ok<-ppm<=mz_tol & rt<=rt_tol
        if(!any(ok)) next
        cand<-cand[ok]; ppm<-ppm[ok]; rt<-rt[ok]; oo<-order(ppm/mz_tol+rt/rt_tol,id$annotation_id[cand]); cand<-cand[oo]; ppm<-ppm[oo]; rt<-rt[oo]
        k<-k+1L; z<-id[cand,,drop=FALSE]; names(z)[names(z)%in%c("mz","rt","polarity")]<-paste0("annotation_",c("mz","rt","polarity"))[match(names(z)[names(z)%in%c("mz","rt","polarity")],c("mz","rt","polarity"))]
        z$feature_id<-ft$feature_id[i]; z$feature_polarity<-ft$polarity[i]; z$annotation_mz_error_ppm<-ppm; z$annotation_rt_error_seconds<-rt; rows[[k]]<-z
        out$annotation_match_type[i]<-"same_polarity_mz_rt";out$annotation_mz_error_ppm[i]<-ppm[1];out$annotation_rt_error_seconds[i]<-rt[1];out$annotation_candidate_n[i]<-length(cand)
        keys<-if("compound_id" %in% names(id)) as.character(id$compound_id[cand]) else if("name"%in%names(id)) as.character(id$name[cand]) else id$annotation_id[cand]
        out$annotation_ambiguous[i]<-length(unique(keys))>1L
        for(f in fields) {v<-unique(as.character(id[[f]][cand]));v<-v[!is.na(v)&nzchar(v)];out[[f]][i]<-if(length(v)) paste(v,collapse=" | ") else NA_character_}
        out$annotated[i]<-TRUE
      }
    }
    candidates<-if(length(rows)) bind_rows(rows) else data.frame(feature_id=character(),annotation_id=character(),annotation_polarity=character(),feature_polarity=character(),annotation_mz_error_ppm=numeric(),annotation_rt_error_seconds=numeric())
    write_csv2(candidates,file.path(dirs$annotation,"annotation_candidates.csv"));write_csv2(out,file.path(dirs$annotation,"annotation_full.csv"))
    write_csv2(out |> count(annotated,annotation_ambiguous,name="n_features"),file.path(dirs$annotation,"annotation_summary.csv"))
    writeLines("Only same-polarity m/z + RT matches; all candidates retained; no legacy feature-ID transfer; one row per feature in the statistics. No sample abundance imported from annotations.",file.path(dirs$annotation_logs,"annotation_status.txt"))
    invisible(TRUE)
  }

  draw_differential <- function(res, p) {
    dirs$plot <- file.path(result_dir, "04_statistics", "plots")
    si <- p$sample_info
    si_bio <- si[si$group %in% c(case_group, control_group), , drop = FALSE]
    labels <- head(res |> filter(classification != "not_sig") |> arrange(limma_p), 12); volcano <- ggplot(res, aes(log2FC, -log10(pmax(limma_p, .Machine$double.xmin)), color = direction, shape = classification)) + geom_hline(yintercept = -log10(p_cutoff), linetype = 2, color = "grey65") + geom_vline(xintercept = c(-log2(fc_cutoff), log2(fc_cutoff)), linetype = 2, color = "grey75") + geom_point(alpha = .75, size = 1.4) + ggrepel::geom_text_repel(data = labels, aes(label = ifelse(is.na(name), feature_id, name)), size = 2.7, max.overlaps = 20, show.legend = FALSE) + scale_color_manual(values = direction_palette[c(direction_control, direction_case, "not_sig")], breaks = c(direction_control, direction_case, "not_sig"), drop = FALSE) + scale_shape_manual(values = c(robust = 16, exploratory = 17, not_sig = 1), labels = c(robust = "BH + FC supported", exploratory = "Nominal-P candidate", not_sig = "Not selected"), drop = FALSE) + theme_classic(base_size = 10) + labs(x = paste0("log2 fold change (", case_group, " - ", control_group, ")"), y = "-log10 limma P", color = "Direction", shape = "Evidence")
    save_plot(volcano, file.path(dirs$plot, paste0(comparison_prefix, "_volcano")), 7, 5.5)
    top <- head(res |> filter(classification != "not_sig") |> arrange(desc(candidate_score)) |> pull(feature_id), 20); if (length(top)) { long <- as.data.frame(p$log2[top, , drop = FALSE], check.names = FALSE) |> tibble::rownames_to_column("feature_id") |> pivot_longer(-feature_id, names_to = "sample", values_to = "log2_intensity") |> left_join(si, by = "sample") |> filter(group != qc_group); long$group <- factor(long$group, levels = c(control_group, case_group)); bx <- ggplot(long, aes(group, log2_intensity, fill = group)) + geom_boxplot(outlier.shape = NA, linewidth = .2) + geom_point(position = position_jitter(width = .1, seed = 42), size = 1, alpha = .85) + facet_wrap(~feature_id, scales = "free_y", ncol = 4) + theme_classic(base_size = 8) + scale_fill_manual(values = palette) + labs(x = NULL, y = "log2 normalized intensity", fill = NULL); save_plot(bx, file.path(dirs$plot, paste0(comparison_prefix, "_top_feature_boxplots")), 10, 8); hm <- p$scaled[top, si_bio$sample, drop = FALSE]; hm <- hm[rowSums(!is.finite(hm))==0,,drop=FALSE]; ann_col <- data.frame(group = si_bio$group); rownames(ann_col) <- si_bio$sample; save_heatmap(hm, file.path(dirs$plot, paste0(comparison_prefix, "_top_feature_heatmap")), 9,
      annotation_col = ann_col, annotation_colors = list(group = palette), border_color = NA, show_colnames = TRUE) }
    invisible(TRUE)
  }
  draw_pathway <- function(vals) {
    dirs$plot <- file.path(result_dir, "06_pathway", "plots")
    top <- head(arrange(vals, p), 20)
    if (nrow(top)) {
      pp <- ggplot(top, aes(-log10(pmax(p, .Machine$double.xmin)), reorder(pathway, -log10(pmax(p, .Machine$double.xmin))), fill = log2FC)) +
        geom_col() + scale_fill_gradient2(low = pfos_palette("diverging")[["low"]], mid = pfos_palette("diverging")[["mid"]], high = pfos_palette("diverging")[["high"]], midpoint = 0) +
        labs(x = "-log10 P", y = NULL, fill = paste0("log2FC\n", case_group, "-", control_group))
      save_plot(pp, file.path(dirs$plot, "pathway_quantitative_statistics"), 8, 6)
    }
  }
  differential <- function() {
    p <- readRDS(file.path(dirs$qc_objects,"processed_data.rds")); ann <- readr::read_csv(file.path(dirs$annotation,"annotation_full.csv"),show_col_types=FALSE)
    si<-p$sample_info; si<-si[si$group %in% c(control_group,case_group),,drop=FALSE]; mat<-p$log2[,si$sample,drop=FALSE]
    fit_one <- function(x,meta,order_adjust=FALSE) {
      grp<-factor(meta$group,levels=c(control_group,case_group)); design<-model.matrix(~0+grp);colnames(design)<-make.names(levels(grp))
      if(order_adjust) { if(any(!is.finite(meta$run_order))) stop("Run-order sensitivity needs measured acquisition order");design<-cbind(design,run_order_scaled=as.numeric(scale(meta$run_order))) }
      if(qr(design)$rank<ncol(design)) stop("Design is not identifiable")
      fit<-limma::lmFit(x,design); cm<-limma::makeContrasts(contrasts=paste0(make.names(case_group),"-",make.names(control_group)),levels=design)
      fit<-limma::eBayes(limma::contrasts.fit(fit,cm),robust=TRUE)
      tt<-limma::topTable(fit,number=Inf,sort.by="none",adjust.method="BH",confint=.95)
      data.frame(feature_id=rownames(tt),log2FC=tt$logFC,ci_low=tt$CI.L,ci_high=tt$CI.R,limma_p=tt$P.Value,fdr=tt$adj.P.Val,moderated_t=tt$t)
    }
    res<-fit_one(mat,si,run_order_adjustment=="on")
    feature<-p$annotation[match(res$feature_id,p$annotation$feature_id),,drop=FALSE]
    res$mz<-feature$mz;res$rt<-feature$rt;res$polarity<-feature$polarity;res$mean_case<-rowMeans(mat[,si$group==case_group,drop=FALSE],na.rm=TRUE);res$mean_control<-rowMeans(mat[,si$group==control_group,drop=FALSE],na.rm=TRUE);res$fold_change<-2^res$log2FC
    auc<-function(v){a<-v[si$group==case_group];b<-v[si$group==control_group];a<-a[is.finite(a)];b<-b[is.finite(b)];if(!length(a)||!length(b))return(NA_real_);mean(outer(a,b,">")+outer(a,b,"==")/2)}
    res$auc_case_vs_control<-apply(mat,1,auc);res$rank_biserial<-2*res$auc_case_vs_control-1
    res<-left_join(res,p$qc_cv |> select(feature_id,qc_rsd),by="feature_id")
    res<-left_join(res,ann |> select(-any_of(c("mz","rt","polarity",si$sample))),by="feature_id")
    robust<-is.finite(res$fdr)&res$fdr<fdr_cutoff&abs(res$log2FC)>=log2(fc_cutoff);nominal<-is.finite(res$limma_p)&res$limma_p<p_cutoff&abs(res$log2FC)>=log2(fc_cutoff)
    res$classification<-if(significance=="fdr")ifelse(robust,"robust","not_sig")else if(significance=="nominal")ifelse(nominal,"exploratory","not_sig")else ifelse(robust,"robust",ifelse(nominal,"exploratory","not_sig"))
    res$direction<-ifelse(res$classification=="not_sig","not_sig",ifelse(res$log2FC>0,direction_case,direction_control));res$qc_rsd_pass<-is.na(res$qc_rsd)|res$qc_rsd<=qc_rsd_cutoff;res$candidate_score<--log10(pmax(res$limma_p,.Machine$double.xmin))*abs(res$log2FC)
    sensitivity<-list()
    sensitivity[[1]]<-transform(fit_one(p$log2_unfilled[,si$sample,drop=FALSE],si),analysis="unfilled_fixed_factors",omitted_sample=NA_character_)
    if(all(is.finite(si$run_order))) sensitivity[[2]]<-transform(fit_one(mat,si,TRUE),analysis="run_order_adjusted",omitted_sample=NA_character_)
    for(j in seq_len(nrow(si))) sensitivity[[length(sensitivity)+1L]]<-transform(fit_one(mat[,-j,drop=FALSE],si[-j,,drop=FALSE]),analysis="leave_one_out_fixed_features_factors",omitted_sample=si$sample[j])
    sens<-bind_rows(sensitivity);sens$main_log2FC<-res$log2FC[match(sens$feature_id,res$feature_id)];sens$same_sign<-sign(sens$log2FC)==sign(sens$main_log2FC)
    write_csv2(sens,file.path(dirs$stat,"sensitivity_effects.csv"))
    write_csv2(sens |> group_by(feature_id,analysis) |> summarise(n_fits=n(),n_same_sign=sum(same_sign,na.rm=TRUE),min_log2FC=min(log2FC,na.rm=TRUE),max_log2FC=max(log2FC,na.rm=TRUE),max_p=max(limma_p,na.rm=TRUE),.groups="drop"),file.path(dirs$stat,"sensitivity_summary.csv"))
    res<-arrange(res,limma_p)
    write_csv2(res,file.path(dirs$stat,paste0(comparison_prefix,"_differential_features.csv")));write_csv2(filter(res,is.finite(fdr),fdr<fdr_cutoff,abs(log2FC)>=log2(fc_cutoff)),file.path(dirs$stat,paste0(comparison_prefix,"_robust_differential_features.csv")));write_csv2(filter(res,classification=="exploratory"),file.path(dirs$stat,paste0(comparison_prefix,"_exploratory_candidates.csv")));write_csv2(res |> count(classification,direction,name="n_features"),file.path(dirs$stat,paste0(comparison_prefix,"_summary.csv")))
    cpath<-resolve_path(cfg_get("external_statistics_table",""))
    if(company_comparison=="on"&&nzchar(cpath)) { write_csv2(readr::read_csv(cpath,show_col_types=FALSE),file.path(dirs$stat,"external_company_statistics.csv"));writeLines("Vendor statistics preserved independently; legacy peak IDs are not equivalent to rerun feature IDs; no sign reversal or join to the statistical matrix.",file.path(dirs$stat_logs,"company_comparison_status.txt")) }
    draw_differential(res,p);invisible(TRUE)
  }

  pathway <- function() {
    writeLines("Legacy vendor pathway scores are excluded from current inference. Entity-level classes and pathways are generated by the declared chemical-entity producer after feature statistics.",file.path(dirs$pathway_logs,"pathway_status.txt"))
    invisible(TRUE)
  }

  report <- function() {
    proc <- readRDS(file.path(dirs$qc_objects, "processed_data.rds"))
    res <- readr::read_csv(file.path(dirs$stat, paste0(comparison_prefix, "_differential_features.csv")), show_col_types = FALSE)
    inv <- if (file.exists(file.path(dirs$audit, "inventory_summary.csv"))) readr::read_csv(file.path(dirs$audit, "inventory_summary.csv"), show_col_types = FALSE) else data.frame()
    spectra <- if (file.exists(file.path(dirs$audit, "mzml_spectra_summary.csv"))) readr::read_csv(file.path(dirs$audit, "mzml_spectra_summary.csv"), show_col_types = FALSE) else data.frame()
    ms1_total <- if (nrow(spectra)) sum(spectra$ms1_spectra, na.rm = TRUE) else NA_real_
    ms2_total <- if (nrow(spectra)) sum(spectra$ms2_spectra, na.rm = TRUE) else NA_real_
    robust <- sum(is.finite(res$fdr) & res$fdr < fdr_cutoff & abs(res$log2FC) >= log2(fc_cutoff), na.rm = TRUE)
    exploratory <- sum(is.finite(res$limma_p) & res$limma_p < p_cutoff & abs(res$log2FC) >= log2(fc_cutoff), na.rm = TRUE)
    annotated <- sum(!is.na(res$name) & nzchar(as.character(res$name)), na.rm = TRUE)
    qc_bad <- sum(proc$feature_qc$qc_rsd > qc_rsd_cutoff, na.rm = TRUE)
    order_text <- paste(proc$sample_info |> arrange(run_order) |> pull(sample), collapse = " → ")
    peak_source_text <- if (nrow(proc$source)) as.character(proc$source$source[[1]]) else "modern_xcms"
    peak_detection_note <- "- 主定量集合要求两组分别达到真实填峰前检出阈值；XCMS重新积分后的残余缺失保留NA，不做数值填补。"
    sample_tab <- paste(capture.output(knitr::kable(proc$sample_info |> select(any_of(c("sample", "group", "run_order", "acquired_at"))))), collapse = "\n")
    top <- res |> filter(classification != "not_sig") |> arrange(desc(candidate_score)) |> head(15)
    top_tab <- if (nrow(top)) paste(capture.output(knitr::kable(top |> select(any_of(c("feature_id", "name", "polarity", "mz", "rt", "log2FC", "fold_change", "limma_p", "fdr", "classification", "direction"))))), collapse = "\n") else "无符合当前策略的候选特征。"
    report_path <- file.path(dirs$audit_logs, paste0(safe(cfg_get("project_name","LCMS")),"_full_report.md"))
    lines <- c("# PFOS vs WT 小鼠肝脏代谢组分析报告", "", paste0("生成时间：", format(Sys.time(), "%Y-%m-%d %H:%M:%S %Z")), "", "## 1. 研究设计与流程", "", "- 研究对象：F1 小鼠肝脏；比较方向固定为 `PFOS - WT`。", paste0("- QC 表示质量控制样本；本批次 QC 来源尚未确认，因此当前默认按 `qc_role=", qc_role, "` 处理。"), paste0("- 有效配置：`", file.path(dirs$audit_logs, "effective_config.yml"), "`。"), paste0("- 原始进样顺序：", order_text), "", sample_tab, "", "## 2. 原始数据与 XCMS", "", paste0("- WIFF 文件：", if (nrow(inv)) inv$value[inv$metric == "wiff_files"] else "NA", "；mzML 文件：", if (nrow(inv)) inv$value[inv$metric == "mzml_files"] else "NA", "。"), paste0("- MS1 谱图数：", ifelse(is.finite(ms1_total), format(ms1_total, scientific = FALSE), "NA"), "；MS2 谱图数：", ifelse(is.finite(ms2_total), format(ms2_total, scientific = FALSE), "NA"), "。"), paste0("- 峰表特征数：", nrow(proc$log2), "；填峰前检出矩阵和填峰后矩阵分别保存。"), "- POS/NEG 分开处理，保留 MS2 注释证据。", paste0("- 峰表来源：", peak_source_text, "。"), peak_detection_note, "", "## 3. QC、过滤与归一化", "", paste0("- 生物组检出率阈值：", detection_cutoff, "；QC RSD 阈值：", qc_rsd_cutoff, "。"), paste0("- QC 硬过滤：", qc_filter, "；漂移校正：", drift_correction, "；归一化：", normalization, "。"), paste0("- 过滤后特征数：", nrow(proc$log2), "；QC RSD 超阈值特征数：", qc_bad, "。"), "- 输出 TIC/BPC 峰面积代理、峰数、缺失率、RLA、D-ratio、真实进样顺序、分极性 PCA 和相关性诊断。", "", "## 4. PFOS vs WT 差异结果", "", paste0("- 稳健差异特征：", robust, "（FDR < ", fdr_cutoff, " 且（FC ≥ ", fc_cutoff, " 或 FC ≤ 1/", fc_cutoff, "））。"), paste0("- 探索候选特征：", exploratory, "（名义 P < ", p_cutoff, " 且（FC ≥ ", fc_cutoff, " 或 FC ≤ 1/", fc_cutoff, "），不表述为 FDR 显著）。"), paste0("- 有注释名称的特征：", annotated, "；未注释条目仅称代谢特征。"), "", top_tab, "", "## 5. 注释与通路", "", "- MetDNA 仅按同极性、m/z 和 RT 容差匹配，保留全部候选身份；报告匹配误差和歧义。", "- 不使用相关系数自动反转公司结果方向；公司统计仅作独立对照。", "- 旧厂商通路分数退出当前推断；实体、类别和通路由显式下游生产者按身份、成员和背景资格独立生成。", "", "## 6. 结果解释边界", "", "- 小样本条件下，名义候选用于后续验证，不等同于多重校正显著代谢物。", "- 注释 level 2/3.x 代表相应证据等级，不等同于 level 1 标准品确认。", "- 异常样本只做标记，不由 PCA 自动删除。", "", "## 7. 输出与复现", "", "- QC：`result/03_qc/`；统计：`result/04_statistics/`；注释：`result/05_annotation/`；通路：`result/06_pathway/`。", "- 审计：`result/01_audit/`，包括有效配置、软件版本、R sessionInfo、输入文件哈希和真实进样顺序。")
    writeLines(lines, report_path)
    figures <- list.files(result_dir, "[.]png$", recursive = TRUE)
    page <- c('<!doctype html><html lang="zh"><meta charset="utf-8"><style>body{font:16px sans-serif;max-width:1100px;margin:auto;padding:30px}img{max-width:100%}</style>',
      paste0("<p>", lines, "</p>"), paste0('<figure><h3>', basename(figures), '</h3><img src="', substring(figures,nchar(result_dir)+2L), '"><figcaption>原分析完整图件；解释边界与统计见上文。</figcaption></figure>'), "</html>")
    writeLines(page, file.path(result_dir, "index.html"))
    invisible(report_path)
  }

  if (plots_only) {
    needed <- c(file.path(dirs$qc_objects, "processed_data.rds"),
      file.path(dirs$stat, paste0(comparison_prefix, "_differential_features.csv")))
    pathway_input <- file.path(dirs$pathway, "pathway_quantitative_statistics.csv")
    if (file.exists(pathway_input)) needed <- c(needed, pathway_input)
    missing <- needed[!file.exists(needed)]
    if (length(missing)) stop("缺少冻结的绘图来源：", paste(missing, collapse = ", "), call. = FALSE)
    p <- readRDS(needed[1])
    if (anyDuplicated(p$sample_info$sample) || !identical(colnames(p$log2), as.character(p$sample_info$sample))) stop("绘图矩阵与样本身份不一致")
    set.seed(20261012)
    plot_qc()
    draw_differential(readr::read_csv(needed[2], show_col_types = FALSE), p)
    if (length(needed) > 2) draw_pathway(readr::read_csv(needed[3], show_col_types = FALSE))
    message("Completed plots-only; 未调用统计检验或上游流程")
    return(invisible(TRUE))
  }
  module <- opts$module %||% "all"
  if (module %in% c("audit","inventory","all","upstream")) { inv<-inventory(); tool_audit();effective_config();manifest(c(inv$raw$raw_file,inv$mzml$file,sample_info_file,config_file,resolve_path(cfg_get("input.mzml_manifest","")),resolve_path(cfg_get("annotation.table","")))) }
  if (module %in% c("xcms","upstream","all")) {
    peak_files <- file.path(dirs$peak,c("abundance_matrix_detected.csv","abundance_matrix_filled.csv","feature_annotation.csv","peak_source.csv"))
    if (isTRUE(opts$force) || !all(file.exists(peak_files))) {
      if(cfg_get("input.mode")=="mzml") run_xcms_modern() else import_peak_table()
    }
  }
  if(module %in% c("preprocess","qc","downstream","all")) preprocess()
  if(module %in% c("plots","qc","downstream","all")) plot_qc()
  if(module %in% c("annotate","annotation","downstream","all")) annotate()
  if(module %in% c("stats","differential","downstream","all")) differential()
  if(module %in% c("pathway","downstream","all")) pathway()
  if(module %in% c("report","downstream","all")) report()
  message("Completed module: ",module)
  invisible(TRUE)
}
