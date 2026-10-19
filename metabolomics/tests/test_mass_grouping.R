# Synthetic mass/RT counterexample. No project intensity or biological claim.
suppressPackageStartupMessages(library(xcms))
args<-commandArgs(TRUE);source(args[[1]])
p<-cbind(mz=c(100+seq(-2,3)*1e-5,100.03+seq(-2,3)*1e-5,100),
 rt=c(10+seq(-3,2)*.1,10+seq(-3,2)*.1,10.6),sample=c(1:6,1:6,1),into=c(10:15,20:25,1000))
sg<-rep(c('C','T'),each=3)
f<-xcms::do_groupChromPeaks_density(p,sampleGroups=sg,bw=5,minFraction=.5,binSize=.001,ppm=15)
wide<-xcms::do_groupChromPeaks_density(p,sampleGroups=sg,bw=5,minFraction=.5,binSize=.25,ppm=0)
stopifnot(nrow(f)==2L,nrow(wide)==1L)
a<-metabo_mass_group_audit(p,f,.001,15)
stopifnot(all(a$mass_bin_pass),max(a$centroid_span_ppm)<1)
err<-try(metabo_mass_group_audit(p,wide,.001,15),silent=TRUE)
stopifnot(inherits(err,'try-error'))
# XCMS's exact featureValues implementation selects one median-RT-nearest index.
values<-get('.feature_values',asNamespace('xcms'))
med<-values(p,f,'medret',colnames=paste0('S',1:6))
summed<-values(p,f,'sum',colnames=paste0('S',1:6))
idx<-values(p,f,'medret',value='index',colnames=paste0('S',1:6))
stopifnot(isTRUE(all.equal(unname(med),matrix(p[idx,'into'],nrow(f)),check.attributes=FALSE)),max(med)<30,max(summed)>1000)
# API trap: zero absolute bin passes construction but fails actual break construction.
zero<-try(get('breaks_ppm',asNamespace('xcms'))(100,101,by=0,ppm=7.5),silent=TRUE)
stopifnot(inherits(zero,'try-error'))
cat('PASS separated two ions; rejected wide mixed group; medret one real area, not sum/max; binSize zero trap\n')
