# Cluster a dataset's cells from its count matrices, for datasets deposited without their authors' clusters or
# embedding (most GEO single-cell series): Seurat 5's standard workflow, the samples integrated by RPCA.
#   Rscript seurat_cluster.R <samples.tsv> <out dir> [resolution = 0.8] [dims = 30] [min genes = 200] [max mito % = 100]
# samples.tsv (with a header): sample, path[, min_genes]. A path is a 10x matrix folder (matrix.mtx.gz,
# features.tsv.gz, barcodes.tsv.gz) or a 10x .h5 file. Cells with fewer genes than `min genes` (the sample's own, else
# the argument) are left out: deposited matrices are sometimes every droplet, and the threshold that gives the paper's
# cell counts is the one to use. Cells with more than `max mito` % of their UMIs in mitochondrial genes (ND1-6, ND4L,
# COX1-3, ATP6, ATP8, CYTB, with or without mt-) are left out too.
# Writes what celldata reads (readers.read_export_dir): counts.h5 (the raw counts, the features' IDs and names),
# obs.tsv.gz (sample, seurat_clusters, nCount_RNA, nFeature_RNA), obs_levels.tsv and reductions/umap.tsv.gz.
suppressPackageStartupMessages({
  library(Seurat)
  library(Matrix)
  library(hdf5r)
})
args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 2) stop("usage: Rscript seurat_cluster.R <samples.tsv> <out dir> [resolution] [dims]")
s <- read.delim(args[1], colClasses = "character")
out <- args[2]
res <- if (length(args) >= 3) as.numeric(args[3]) else 0.8
dims <- seq_len(if (length(args) >= 4) as.integer(args[4]) else 30)
min_genes <- if (length(args) >= 5) as.integer(args[5]) else 200
max_mito <- if (length(args) >= 6) as.numeric(args[6]) else 100
set.seed(1)
options(future.globals.maxSize = Inf)  # RPCA integration passes the whole object around (GBs for 50,000 cells)
dir.create(file.path(out, "reductions"), recursive = TRUE, showWarnings = FALSE)

features_of <- function(path) {  # the IDs and names of a sample's features, in the matrix's order
  if (grepl("\\.h5$", path)) {
    f <- H5File$new(path, mode = "r")
    on.exit(f$close_all())
    keep <- f[["matrix/features/feature_type"]][] == "Gene Expression"
    return(data.frame(id = unprefix(f[["matrix/features/id"]][][keep]), name = unprefix(f[["matrix/features/name"]][][keep])))
  }
  ft <- read.delim(gzfile(file.path(path, "features.tsv.gz")), header = FALSE, colClasses = "character")
  if (ncol(ft) >= 3) ft <- ft[ft[[3]] == "Gene Expression", ]
  data.frame(id = unprefix(ft[[1]]), name = unprefix(if (ncol(ft) >= 2) ft[[2]] else ft[[1]]))
}
unprefix <- function(x) sub("^gene:", "", x)  # STARsolo with Ensembl's GTF writes "gene:ENSSSAG..."
counts_of <- function(path) {
  m <- if (grepl("\\.h5$", path)) Read10X_h5(path, use.names = FALSE) else Read10X(path, gene.column = 1)
  if (is.list(m)) m <- m[["Gene Expression"]]
  rownames(m) <- unprefix(rownames(m))
  m
}

feats <- do.call(rbind, lapply(s$path, features_of))  # every sample's: their annotations may differ a little
feats <- feats[!duplicated(feats$id), ]
objs <- lapply(seq_len(nrow(s)), function(i) {
  m <- counts_of(s$path[i])
  colnames(m) <- paste(s$sample[i], colnames(m), sep = "_")
  mg <- if ("min_genes" %in% names(s) && !is.na(s$min_genes[i]) && nzchar(s$min_genes[i])) as.integer(s$min_genes[i]) else min_genes
  o <- suppressWarnings(CreateSeuratObject(m, project = s$sample[i], min.features = mg))
  o$sample <- s$sample[i]
  mito <- intersect(rownames(o), feats$id[grepl("^(mt-)?(nd[1-6]|nd4l|cox?[1-3]|atp[68]|cytb|cyb)$", feats$name, ignore.case = TRUE)])
  if (max_mito < 100 && length(mito)) {
    o$percent_mito <- PercentageFeatureSet(o, features = mito)
    o <- subset(o, subset = percent_mito <= max_mito)
  }
  cat(s$sample[i], ":", ncol(o), "cells with", mg, "genes or more",
      if (max_mito < 100) paste0("and ", max_mito, "% mitochondrial UMIs or less (", length(mito), " genes)") else "", "\n")
  o
})
obj <- if (length(objs) > 1) merge(objs[[1]], objs[-1]) else objs[[1]]
obj <- NormalizeData(obj, verbose = FALSE)
obj <- FindVariableFeatures(obj, nfeatures = 2000, verbose = FALSE)
obj <- ScaleData(obj, verbose = FALSE)
obj <- RunPCA(obj, npcs = max(dims), verbose = FALSE)
red <- "pca"
if (length(objs) > 1) {
  obj <- tryCatch({
    o <- IntegrateLayers(obj, method = RPCAIntegration, orig.reduction = "pca", new.reduction = "integrated", verbose = FALSE)
    red <- "integrated"
    o
  }, error = function(e) {
    cat("RPCA integration failed (", conditionMessage(e), "): clustering the merged samples\n")
    obj
  })
}
obj <- FindNeighbors(obj, reduction = red, dims = dims, verbose = FALSE)
obj <- FindClusters(obj, resolution = res, verbose = FALSE)
obj <- RunUMAP(obj, reduction = red, dims = dims, verbose = FALSE)
obj <- JoinLayers(obj)

counts <- as(LayerData(obj, assay = "RNA", layer = "counts"), "CsparseMatrix")
# Seurat turns _ into - in feature names: map them back to the deposited IDs, in the matrix's order
ids <- feats$id[match(rownames(counts), gsub("_", "-", feats$id))]
names <- feats$name[match(rownames(counts), gsub("_", "-", feats$id))]
f <- H5File$new(file.path(out, "counts.h5.part"), mode = "w")
mg <- f$create_group("matrix")
mg[["data"]] <- as.integer(round(counts@x))
mg[["indices"]] <- counts@i
mg[["indptr"]] <- counts@p
mg[["shape"]] <- c(nrow(counts), ncol(counts))
mg[["barcodes"]] <- colnames(counts)
g <- mg$create_group("features")
g[["id"]] <- ids
g[["name"]] <- ifelse(is.na(names), ids, names)
g[["feature_type"]] <- rep("Gene Expression", nrow(counts))
f$close_all()

obs <- data.frame(barcode = colnames(obj), sample = obj$sample, seurat_clusters = obj$seurat_clusters,
                  nCount_RNA = obj$nCount_RNA, nFeature_RNA = obj$nFeature_RNA)
lev <- rbind(data.frame(column = "sample", level = s$sample),
             data.frame(column = "seurat_clusters", level = levels(obj$seurat_clusters)))
write.table(lev, file.path(out, "obs_levels.tsv"), sep = "\t", quote = FALSE, row.names = FALSE)
con <- gzfile(file.path(out, "obs.tsv.gz"), "w")
write.table(obs, con, sep = "\t", quote = FALSE, row.names = FALSE)
close(con)
e <- Embeddings(obj, "umap")
con <- gzfile(file.path(out, "reductions", "umap.tsv.gz"), "w")
write.table(data.frame(barcode = rownames(e), x = e[, 1], y = e[, 2]), con, sep = "\t", quote = FALSE, row.names = FALSE)
close(con)
writeLines(c(paste("resolution", res), paste("dims", max(dims)), paste("min_genes", min_genes), paste("max_mito", max_mito),
             paste("reduction", red),
             paste("seurat", packageVersion("Seurat"))),
           file.path(out, "clustering.txt"))
file.rename(file.path(out, "counts.h5.part"), file.path(out, "counts.h5"))  # last: its presence means it is complete
cat("clustered", ncol(counts), "cells into", nlevels(obj$seurat_clusters), "clusters (", red, ") ->", out, "\n")
