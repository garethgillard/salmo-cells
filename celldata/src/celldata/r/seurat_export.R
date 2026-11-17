# Export a Seurat object's raw counts, cell metadata and 2-D reductions for celldata (readers.read_export_dir):
#   Rscript seurat_export.R <object.rds> <assay> <out dir>
# Writes <out>/counts.h5 (Cell Ranger's HDF5 layout: matrix/data, indices, indptr, shape, barcodes, features/id,
# features/name, features/feature_type), obs.tsv.gz (the meta.data, first column `barcode`), obs_levels.tsv (each
# factor column's levels in order) and reductions/<name>.tsv.gz (barcode and the first two dimensions).
# Needs SeuratObject >= 5 and hdf5r. Objects saved by Seurat 3 or 4 are updated first; Seurat 5 split layers are joined.
suppressPackageStartupMessages({
  library(SeuratObject)
  library(Matrix)
  library(hdf5r)
})
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 3) stop("usage: Rscript seurat_export.R <object.rds> <assay> <out dir>")
obj <- readRDS(args[1])
assay <- args[2]
out <- args[3]
dir.create(file.path(out, "reductions"), recursive = TRUE, showWarnings = FALSE)

obj <- suppressWarnings(suppressMessages(UpdateSeuratObject(obj)))
if (!assay %in% Assays(obj)) stop("no assay '", assay, "' (the object has: ", paste(Assays(obj), collapse = ", "), ")")
a <- obj[[assay]]
if (inherits(a, "Assay5")) a <- JoinLayers(a)
counts <- LayerData(a, layer = "counts")
if (nrow(counts) == 0) stop("assay '", assay, "' has no counts layer")
counts <- as(counts, "CsparseMatrix")
counts <- counts[, colnames(obj)]

f <- H5File$new(file.path(out, "counts.h5.part"), mode = "w")
m <- f$create_group("matrix")
x <- counts@x
m[["data"]] <- if (all(x == round(x))) as.integer(round(x)) else as.double(x)
m[["indices"]] <- counts@i
m[["indptr"]] <- counts@p
m[["shape"]] <- c(nrow(counts), ncol(counts))
m[["barcodes"]] <- colnames(counts)
g <- m$create_group("features")
g[["id"]] <- rownames(counts)
g[["name"]] <- rownames(counts)
g[["feature_type"]] <- rep("Gene Expression", nrow(counts))
f$close_all()

obs <- obj@meta.data
lev <- do.call(rbind, lapply(names(obs), function(col) {
  if (is.factor(obs[[col]])) data.frame(column = col, level = levels(obs[[col]])) else NULL
}))
write.table(if (is.null(lev)) data.frame(column = character(), level = character()) else lev,
            file.path(out, "obs_levels.tsv"), sep = "\t", quote = FALSE, row.names = FALSE)
con <- gzfile(file.path(out, "obs.tsv.gz"), "w")
write.table(cbind(barcode = rownames(obs), obs), con, sep = "\t", quote = FALSE, row.names = FALSE, na = "")
close(con)

for (r in Reductions(obj)) {
  e <- Embeddings(obj, r)
  if (ncol(e) < 2) next
  con <- gzfile(file.path(out, "reductions", paste0(r, ".tsv.gz")), "w")
  write.table(data.frame(barcode = rownames(e), x = e[, 1], y = e[, 2]), con, sep = "\t", quote = FALSE, row.names = FALSE)
  close(con)
}
file.rename(file.path(out, "counts.h5.part"), file.path(out, "counts.h5"))  # last: its presence means the export is complete
cat("exported", ncol(counts), "cells,", nrow(counts), "features of assay", assay, "to", out, "\n")
