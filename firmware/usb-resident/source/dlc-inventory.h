#pragma once
/* Installed metadata and registered content only; no tickets or ownership claims. */
#define DLC_META_LIMIT 8192
#define DLC_PAGE_SIZE 16
static const char *dlc_storage_names[]={"sd","internal","gamecard"};
static const NcmStorageId dlc_stores[]={NcmStorageId_SdCard,NcmStorageId_BuiltInUser,NcmStorageId_GameCard};
static int dlc_key_compare(const void *left,const void *right) {
    const NcmContentMetaKey *a=left,*b=right;
    if(a->id!=b->id)return a->id<b->id?-1:1;
    return a->version>b->version?-1:a->version<b->version?1:0;
}
// Export a bounded inventory of registered IDs for comparison with a local
// package. Never expose a partial set, even when presence checks succeed.
#define DLC_PAYLOAD_LIMIT 16
typedef struct {
    NcmContentId meta, payload[DLC_PAYLOAD_LIMIT];
    unsigned metas, count;
} DlcIdentity;
static bool dlc_content_present(NcmContentMetaDatabase *db,NcmContentStorage *store,const NcmContentMetaKey *key,DlcIdentity *identity) {
    NcmContentInfo info[16];bool any=false;
    for(s32 at=0;at<1024;at+=16){
        s32 count=0;Result rc=ncmContentMetaDatabaseListContentInfo(db,&count,info,16,key,at);
        if(R_FAILED(rc)||count<0||count>16)return false;
        for(s32 i=0;i<count;i++){
            bool present=false;s64 size=0;u64 expected=((u64)info[i].size_high<<32)|info[i].size_low;
            if(R_FAILED(ncmContentStorageHas(store,&present,&info[i].content_id))||!present||
               R_FAILED(ncmContentStorageGetSizeFromContentId(store,&size,&info[i].content_id))||size<0||(u64)size!=expected)return false;
            if(info[i].content_type==NcmContentType_Meta){
                identity->meta=info[i].content_id;
                identity->metas++;
            }else{
                if(identity->count<DLC_PAYLOAD_LIMIT)identity->payload[identity->count]=info[i].content_id;
                identity->count++;
            }
            any=true;SD_COOPERATE();
        }
        if(count<16)return any;
    }
    return false;
}
static bool native_dlcs(int fd,const char *storage,unsigned cursor) {
    unsigned slot=0;for(;slot<3;slot++)if(!strcmp(storage,dlc_storage_names[slot]))break;
    if(slot==3||cursor>DLC_META_LIMIT||cursor%DLC_PAGE_SIZE)return sd_error(fd,"dlc-cursor-or-storage");
    bool available=true,complete=true,initialized=false,db_open=false,store_open=false;
    const char *error="";NcmContentMetaDatabase db;NcmContentStorage store;
    NcmContentMetaKey *keys=NULL;unsigned total=0;
    if(slot!=1){
        FsDeviceOperator device;Result rc=fsOpenDeviceOperator(&device);
        if(R_FAILED(rc)){complete=false;error="storage-presence-unavailable";goto reply;}
        rc=slot==0?fsDeviceOperatorIsSdCardInserted(&device,&available):fsDeviceOperatorIsGameCardInserted(&device,&available);
        fsDeviceOperatorClose(&device);
        if(R_FAILED(rc)){complete=false;error="storage-presence-unavailable";goto reply;}
        if(!available)goto reply;
    }
    if(R_FAILED(ncmInitialize())){complete=false;error="content-manager-unavailable";goto reply;}initialized=true;
    if(R_FAILED(ncmOpenContentMetaDatabase(&db,dlc_stores[slot]))){complete=false;error="metadata-unavailable";goto reply;}db_open=true;
    NcmContentMetaKey first;s32 count=0,written=0;
    /* Type Unknown with id=0 lists all IDs; a typed query filters by parent ID. */
    Result rc=ncmContentMetaDatabaseList(&db,&count,&written,&first,1,NcmContentMetaType_Unknown,0,0,UINT64_MAX,NcmContentInstallType_Full);
    if(R_FAILED(rc)||count<0||count>DLC_META_LIMIT||written<0||written>1){complete=false;error="metadata-list-unavailable-or-too-large";goto reply;}
    if(count){
        keys=calloc((size_t)count,sizeof(*keys));
        if(!keys){complete=false;error="inventory-memory-unavailable";goto reply;}
        s32 actual=0;
        rc=ncmContentMetaDatabaseList(&db,&actual,&written,keys,count,NcmContentMetaType_Unknown,0,0,UINT64_MAX,NcmContentInstallType_Full);
        if(R_FAILED(rc)||actual!=count||written!=count){complete=false;error="metadata-list-changed-or-unavailable";goto reply;}
        qsort(keys,(size_t)written,sizeof(*keys),dlc_key_compare);
        for(s32 i=0;i<written;i++)if(keys[i].type==NcmContentMetaType_AddOnContent){
            if((keys[i].id>>48)!=0x0100||(keys[i].id&0x1fff)<0x1000){complete=false;error="invalid-dlc-metadata";goto reply;}
            if(!total||keys[i].id!=keys[total-1].id)keys[total++]=keys[i];
        }
    }
    if(total&&R_FAILED(ncmOpenContentStorage(&store,dlc_stores[slot]))){complete=false;error="content-storage-unavailable";goto reply;}
    store_open=total>0;
 reply:;
    SdHash hash;unsigned char digest[32];char snapshot[65];sd_hash_init(&hash);
    for(unsigned i=0;i<total;i++){sd_hash_update(&hash,&keys[i].id,sizeof(keys[i].id));sd_hash_update(&hash,&keys[i].version,sizeof(keys[i].version));}
    sd_hash_finish(digest,&hash);sd_hex(snapshot,digest,32);
    char start[256];snprintf(start,sizeof(start),"{\"storage\":\"%s\",\"available\":%s,\"complete\":%s,\"snapshot\":\"%s\",\"total\":%u,\"dlcs\":[",storage,available?"true":"false",complete?"true":"false",snapshot,total);
    bool ok=sd_reply(fd,start);unsigned end=cursor;
    if(complete&&available){
        end=cursor+DLC_PAGE_SIZE;if(end>total)end=total;
        for(unsigned i=cursor;ok&&i<end;i++){
            DlcIdentity identity={0};
            bool present=dlc_content_present(&db,&store,&keys[i],&identity);
            char record[192];
            snprintf(record,sizeof(record),"%s{\"title_id\":\"%016llX\",\"version\":%u,\"storage\":\"%s\",\"complete\":%s",
                     i==cursor?"":",",(unsigned long long)keys[i].id,keys[i].version,storage,present?"true":"false");
            ok=sd_reply(fd,record);
            if(ok&&present&&identity.metas==1&&identity.count<=DLC_PAYLOAD_LIMIT){
                char hex[33];
                sd_hex(hex,identity.meta.c,16);
                snprintf(record,sizeof(record),",\"cnmt_content_id\":\"%s\",\"payload_content_ids\":[",hex);
                ok=sd_reply(fd,record);
                for(unsigned j=0;ok&&j<identity.count;j++){
                    sd_hex(hex,identity.payload[j].c,16);
                    snprintf(record,sizeof(record),"%s\"%s\"",j?",":"",hex);
                    ok=sd_reply(fd,record);
                }
                ok=ok&&sd_reply(fd,"]");
            }
            ok=ok&&sd_reply(fd,"}");SD_COOPERATE();
        }
    }
    char finish[192];snprintf(finish,sizeof(finish),"],\"next\":%d,\"enumeration_error\":\"%s\"}\n",complete&&available&&end<total?(int)end:-1,error);
    if(store_open)ncmContentStorageClose(&store);
    if(db_open)ncmContentMetaDatabaseClose(&db);
    if(initialized)ncmExit();
    free(keys);return ok&&sd_reply(fd,finish);
}
