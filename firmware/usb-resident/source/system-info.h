#pragma once
#include "utf8-text.h"
/* Read-only system inventory; never returns profile credentials. */
static bool native_network_info(int fd) {
    u32 ip=0,mask=0,gateway=0,first=0,second=0;
    Result rc=nifmGetCurrentIpConfigInfo(&ip,&mask,&gateway,&first,&second);
    if(R_FAILED(rc))return sd_error(fd,"network-unavailable");
    NifmNetworkProfileData profile={0};Result pr=nifmGetCurrentNetworkProfile(&profile);
    NifmInternetConnectionType type=0;NifmInternetConnectionStatus status=0;u32 strength=0;
    Result sr=nifmGetInternetConnectionStatus(&type,&strength,&status);
    u32 values[]={ip,mask,gateway,first,second,0,0};if(R_SUCCEEDED(pr)){memcpy(&values[5],profile.ip_setting_data.dns_setting.primary_dns_server.addr,4);memcpy(&values[6],profile.ip_setting_data.dns_setting.secondary_dns_server.addr,4);}char address[7][20];
    for(unsigned i=0;i<7;i++){const unsigned char *b=(const void*)&values[i];snprintf(address[i],sizeof(address[i]),"%u.%u.%u.%u",b[0],b[1],b[2],b[3]);}
    char out[768];snprintf(out,sizeof(out),"{\"ip\":\"%s\",\"subnet_mask\":\"%s\",\"gateway\":\"%s\",\"primary_dns\":\"%s\",\"secondary_dns\":\"%s\",\"configured_primary_dns\":\"%s\",\"configured_secondary_dns\":\"%s\",\"automatic_dns\":%s,\"connection_type\":%u,\"connection_status\":%u,\"wifi_strength\":%u,\"profile_result\":%u,\"status_result\":%u}\n",address[0],address[1],address[2],address[3],address[4],address[5],address[6],R_SUCCEEDED(pr)?(profile.ip_setting_data.dns_setting.is_automatic?"true":"false"):"null",(unsigned)type,(unsigned)status,strength,pr,sr);
    memset(&profile,0,sizeof(profile));return sd_reply(fd,out);
}
/* NS records also exist for content without a base application. A failed
 * latest-key lookup alone cannot distinguish that from an unreadable store.
 * Classify only after checking all present stores, once per sparse NS page. */
typedef struct {
    u64 id;
    bool base,patch,dlc;
} TitleException;

static bool title_classify(TitleException *rows,unsigned n,NcmContentMetaDatabase db[3],const bool opened[3]) {
    FsDeviceOperator device;
    bool present[3]={false,true,false};
    if(R_FAILED(fsOpenDeviceOperator(&device)))return false;
    bool known=R_SUCCEEDED(fsDeviceOperatorIsSdCardInserted(&device,&present[0])) &&
               R_SUCCEEDED(fsDeviceOperatorIsGameCardInserted(&device,&present[2]));
    fsDeviceOperatorClose(&device);
    if(!known)return false;
    for(unsigned s=0;s<3;s++) {
        if(!present[s])continue;
        if(!opened[s])return false;
        NcmContentMetaKey first;
        s32 total=0,written=0;
        Result rc=ncmContentMetaDatabaseList(&db[s],&total,&written,&first,1,
            NcmContentMetaType_Unknown,0,0,UINT64_MAX,NcmContentInstallType_Full);
        if(R_FAILED(rc)||total<0||total>8192||written!=(total?1:0))return false;
        if(!total)continue;
        NcmContentMetaKey *keys=calloc((size_t)total,sizeof(*keys));
        if(!keys)return false;
        s32 actual=0;
        rc=ncmContentMetaDatabaseList(&db[s],&actual,&written,keys,total,
            NcmContentMetaType_Unknown,0,0,UINT64_MAX,NcmContentInstallType_Full);
        if(R_FAILED(rc)||actual!=total||written!=total){free(keys);return false;}
        for(s32 i=0;i<total;i++) {
            const NcmContentMetaKey *key=&keys[i];
            for(unsigned j=0;j<n;j++) {
                TitleException *row=&rows[j];
                if((row->id>>48)!=0x0100||(row->id&0x1fff))continue;
                if(key->id==row->id&&key->type==NcmContentMetaType_Application)row->base=true;
                if(key->id==row->id+0x800&&key->type==NcmContentMetaType_Patch)row->patch=true;
                if(key->type==NcmContentMetaType_AddOnContent&&
                   key->id>=row->id+0x1000&&key->id<=row->id+0x1fff)row->dlc=true;
            }
        }
        free(keys);
        SD_COOPERATE();
    }
    return true;
}

static bool native_titles(int fd,unsigned cursor) {
    if(cursor>100000)return sd_error(fd,"cursor");
    Result rc=nsInitialize();if(R_FAILED(rc))return sd_error(fd,"titles-unavailable");
    Result nc=ncmInitialize();if(R_FAILED(nc)){nsExit();return sd_error(fd,"title-storage-unavailable");}
    NcmContentMetaDatabase databases[3];bool opened[3];const NcmStorageId stores[]={NcmStorageId_SdCard,NcmStorageId_BuiltInUser,NcmStorageId_GameCard};const char *storage_names[]={"sd","internal","gamecard"};
    for(unsigned i=0;i<3;i++)opened[i]=R_SUCCEEDED(ncmOpenContentMetaDatabase(&databases[i],stores[i]));
    NsApplicationRecord records[17]={0};s32 count=0;
    rc=nsListApplicationRecord(records,17,(s32)cursor,&count);
    if(R_FAILED(rc)||count<0||count>17){for(unsigned k=0;k<3;k++)if(opened[k])ncmContentMetaDatabaseClose(&databases[k]);ncmExit();nsExit();return sd_error(fd,"titles-list-failed");}
    bool ok=sd_reply(fd,"{\"titles\":[");static NsApplicationControlData control;
    unsigned emitted=0,omitted=0;bool complete=true;
    TitleException excluded[16]={0};
    for(s32 i=0;ok&&i<count&&i<16;i++) {
        NcmContentMetaKey key={0};unsigned storage=0;
        for(;storage<3;storage++)if(opened[storage]&&R_SUCCEEDED(ncmContentMetaDatabaseGetLatestContentMetaKey(&databases[storage],&key,records[i].application_id))&&key.type==NcmContentMetaType_Application)break;
        if(storage==3){excluded[omitted++].id=records[i].application_id;continue;}
        if(emitted++)ok=sd_reply(fd,",");
        char prefix[100];snprintf(prefix,sizeof(prefix),"{\"title_id\":\"%016llX\",\"name\":",(unsigned long long)records[i].application_id);ok=ok&&sd_reply(fd,prefix);
        u64 actual=0;char name[513]={0};Result nr=nsGetApplicationControlData(NsApplicationControlSource_Storage,records[i].application_id,&control,sizeof(control),&actual);
        if(R_SUCCEEDED(nr)&&actual>=sizeof(control.nacp)) {
            NacpLanguageEntry *entry=NULL;
            if(R_SUCCEEDED(nacpGetLanguageEntry(&control.nacp,&entry))&&entry){
                size_t length=strnlen(entry->name,sizeof(entry->name));
                if(length<sizeof(entry->name)&&utf8_text_valid(entry->name,length))memcpy(name,entry->name,length);
            }
        }
        u64 patch_id=records[i].application_id+0x800;
        u32 patch_version=0;bool has_patch=false;
        for(unsigned store=0;store<3;store++)if(opened[store]){
            NcmContentMetaKey patch={0};
            if(R_SUCCEEDED(ncmContentMetaDatabaseGetLatestContentMetaKey(&databases[store],&patch,patch_id))&&patch.type==NcmContentMetaType_Patch){
                if(!has_patch||patch.version>patch_version)patch_version=patch.version;
                has_patch=true;
            }
        }
        char suffix[192];snprintf(suffix,sizeof(suffix),",\"name_available\":%s,\"storage\":\"%s\",\"version\":%u,\"base_version\":%u,\"patch_version\":%u,\"has_patch\":%s}",name[0]?"true":"false",storage_names[storage],has_patch&&patch_version>key.version?patch_version:key.version,key.version,patch_version,has_patch?"true":"false");
        ok=ok&&sd_string(fd,name)&&sd_reply(fd,suffix);SD_COOPERATE();
    }
    bool classified=ok&&omitted&&title_classify(excluded,omitted,databases,opened);
    for(unsigned k=0;k<3;k++)if(opened[k])ncmContentMetaDatabaseClose(&databases[k]);
    ncmExit();nsExit();
    ok=ok&&sd_reply(fd,"],\"excluded\":[");
    for(unsigned i=0;ok&&i<omitted;i++) {
        const TitleException *row=&excluded[i];
        const char *reason="unresolved";
        if(!classified||row->base||(!row->patch&&!row->dlc))complete=false;
        else if(row->dlc)reason=row->patch?"patch_and_dlc_only":"dlc_only";
        else reason="patch_only";
        char entry[112];
        snprintf(entry,sizeof(entry),"%s{\"title_id\":\"%016llX\",\"reason\":\"%s\"}",
                 i?",":"",(unsigned long long)row->id,reason);
        ok=sd_reply(fd,entry);
    }
    char end[128];snprintf(end,sizeof(end),"],\"next\":%lld,\"complete\":%s,\"dlc_inventory\":true}\n",count>16?(long long)cursor+16:-1LL,complete?"true":"false");return ok&&sd_reply(fd,end);
}
