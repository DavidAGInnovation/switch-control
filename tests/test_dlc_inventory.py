"""Run the actual DLC enumerator against bounded, failure-injecting NCM fixtures."""

import json
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
DRIVER = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <openssl/sha.h>
typedef uint64_t u64;typedef uint32_t u32;typedef int32_t s32;typedef int64_t s64;typedef unsigned Result;
typedef unsigned NcmStorageId;typedef unsigned NcmContentMetaType;typedef unsigned NcmContentInstallType;
enum{NcmContentType_Meta=0,NcmContentType_Data=2,NcmStorageId_SdCard=5,NcmStorageId_BuiltInUser=4,NcmStorageId_GameCard=2,NcmContentMetaType_Unknown=0,NcmContentMetaType_AddOnContent=0x82,NcmContentInstallType_Full=0};
typedef struct{u64 id;u32 version;unsigned char type,install_type,padding[2];}NcmContentMetaKey;
typedef struct{unsigned char c[16];}NcmContentId;
typedef struct{NcmContentId content_id;u32 size_low;unsigned char size_high,attr,content_type,id_offset;}NcmContentInfo;
typedef struct{unsigned id;}NcmContentMetaDatabase;typedef struct{unsigned id;}NcmContentStorage;typedef struct{unsigned id;}FsDeviceOperator;
#define R_FAILED(rc) ((rc)!=0)
#define SD_COOPERATE() ((void)0)
typedef SHA256_CTX SdHash;
#define sd_hash_init SHA256_Init
#define sd_hash_update SHA256_Update
#define sd_hash_finish(out,ctx) SHA256_Final(out,ctx)
static const char *mode;static unsigned sessions,databases,stores,devices,lists;
static const u64 base=0x0100000000010000ULL;
static Result fsOpenDeviceOperator(FsDeviceOperator*d){d->id=1;if(!strcmp(mode,"presence-error"))return 1;devices++;return 0;}
static Result fsDeviceOperatorIsSdCardInserted(FsDeviceOperator*d,bool*out){(void)d;*out=strcmp(mode,"absent")!=0;return 0;}
static Result fsDeviceOperatorIsGameCardInserted(FsDeviceOperator*d,bool*out){(void)d;*out=false;return 0;}
static void fsDeviceOperatorClose(FsDeviceOperator*d){(void)d;devices--;}
static Result ncmInitialize(void){if(!strcmp(mode,"init-error"))return 1;sessions++;return 0;}
static void ncmExit(void){sessions--;}
static Result ncmOpenContentMetaDatabase(NcmContentMetaDatabase*d,NcmStorageId id){d->id=id;if(!strcmp(mode,"db-error"))return 1;databases++;return 0;}
static void ncmContentMetaDatabaseClose(NcmContentMetaDatabase*d){(void)d;databases--;}
static Result ncmOpenContentStorage(NcmContentStorage*s,NcmStorageId id){s->id=id;if(!strcmp(mode,"store-error"))return 1;stores++;return 0;}
static void ncmContentStorageClose(NcmContentStorage*s){(void)s;stores--;}
static Result ncmContentMetaDatabaseList(NcmContentMetaDatabase*d,s32*total,s32*written,NcmContentMetaKey*out,s32 capacity,NcmContentMetaType type,u64 id,u64 first,u64 last,NcmContentInstallType install){
 (void)d;assert(type==0&&id==0&&first==0&&last==UINT64_MAX&&install==0);lists++;
 if(!strcmp(mode,"list-error"))return 1;
 NcmContentMetaKey keys[23]={0};for(unsigned i=0;i<20;i++)keys[i]=(NcmContentMetaKey){.id=base+0x1000+20-i,.version=0,.type=0x82};
 keys[20]=(NcmContentMetaKey){.id=base+0x1001,.version=65536,.type=0x82};
 keys[21]=(NcmContentMetaKey){.id=base,.version=0,.type=0x80};keys[22]=(NcmContentMetaKey){.id=base+0x800,.version=131072,.type=0x81};
 *total=!strcmp(mode,"oversize")?8193:23;if(!strcmp(mode,"changed")&&lists==2)(*total)++;
 *written=capacity<23?capacity:23;memcpy(out,keys,(size_t)*written*sizeof(*out));return 0;
}
static Result ncmContentMetaDatabaseListContentInfo(NcmContentMetaDatabase*d,s32*count,NcmContentInfo*out,s32 capacity,const NcmContentMetaKey*key,s32 at){
 (void)d;assert(capacity==16);if(!strcmp(mode,"content-error")&&key->id==base+0x1004)return 1;
 if(!strcmp(mode,"empty-content")&&key->id==base+0x1005){*count=0;return 0;}
 int total=key->id==base+0x1006?17:2;if(!strcmp(mode,"large"))total=18;*count=total-at;if(*count<0)*count=0;if(*count>capacity)*count=capacity;
 for(s32 i=0;i<*count;i++){memset(&out[i],0,sizeof(out[i]));memcpy(out[i].content_id.c,&key->id,sizeof(key->id));out[i].size_low=32;
  out[i].content_id.c[15]=(unsigned char)(at+i);
  out[i].content_type=(at+i==0||!strcmp(mode,"duplicate-meta"))?NcmContentType_Meta:NcmContentType_Data;
  if(!strcmp(mode,"no-meta"))out[i].content_type=NcmContentType_Data;
 }
 return 0;
}
static Result ncmContentStorageHas(NcmContentStorage*s,bool*out,const NcmContentId*id){(void)s;u64 tid;memcpy(&tid,id->c,sizeof(tid));*out=strcmp(mode,"missing")||tid!=base+0x1002;return 0;}
static Result ncmContentStorageGetSizeFromContentId(NcmContentStorage*s,s64*out,const NcmContentId*id){(void)s;u64 tid;memcpy(&tid,id->c,sizeof(tid));*out=!strcmp(mode,"truncated")&&tid==base+0x1003?31:32;return 0;}
static bool sd_reply(int fd,const char*text){(void)fd;fputs(text,stdout);return true;}
static bool sd_error(int fd,const char*text){(void)fd;printf("{\"error\":\"%s\"}",text);return true;}
static void sd_hex(char*out,const unsigned char*data,size_t size){for(size_t i=0;i<size;i++)sprintf(out+i*2,"%02x",data[i]);}
#include "dlc-inventory.h"
int main(int argc,char**argv){assert(argc==4);mode=argv[1];assert(native_dlcs(1,argv[2],(unsigned)strtoul(argv[3],NULL,10)));assert(!sessions&&!databases&&!stores&&!devices);return 0;}
'''


class DlcInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        source = root / "driver.c"
        source.write_text(DRIVER)
        cls.exe = root / "driver"
        flags = shlex.split(subprocess.check_output(["pkg-config", "--cflags", "--libs", "openssl"], text=True))
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-deprecated-declarations",
                        "-I" + str(HERE / "firmware/usb-resident/source"), str(source), *flags, "-o", str(cls.exe)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def page(self, mode="normal", storage="sd", cursor=0):
        return json.loads(subprocess.check_output([str(self.exe), mode, storage, str(cursor)]))

    def test_sorted_pagination_selects_latest_dlc_metadata_and_checks_all_content(self):
        first, last = self.page(), self.page(cursor=16)
        self.assertEqual((len(first["dlcs"]), first["next"], len(last["dlcs"]), last["next"]), (16, 16, 4, -1))
        self.assertEqual(first["total"], 20)
        self.assertEqual(first["snapshot"], last["snapshot"])
        self.assertEqual(first["dlcs"][0]["version"], 65536)
        self.assertTrue(all(record["complete"] for record in first["dlcs"] + last["dlcs"]))
        ids = [record["title_id"] for record in first["dlcs"] + last["dlcs"]]
        self.assertEqual(ids, sorted(set(ids)))

    def test_metadata_and_payload_ids_are_separate_and_complete(self):
        rows = self.page()["dlcs"]
        self.assertEqual(rows[0]["cnmt_content_id"], "01100100000000010000000000000000")
        self.assertEqual(rows[0]["payload_content_ids"], ["01100100000000010000000000000001"])
        self.assertEqual(len(rows[5]["payload_content_ids"]), 16)
        for mode in ("no-meta", "duplicate-meta", "large"):
            row = self.page(mode)["dlcs"][0]
            self.assertTrue(row["complete"])
            self.assertNotIn("cnmt_content_id", row)
            self.assertNotIn("payload_content_ids", row)

    def test_absent_removable_storage_is_distinct_from_unreadable_storage(self):
        for storage, mode in (("gamecard", "normal"), ("sd", "absent")):
            page = self.page(mode, storage)
            self.assertFalse(page["available"])
            self.assertTrue(page["complete"])
            self.assertEqual(page["dlcs"], [])
        for mode in ("presence-error", "init-error", "db-error", "store-error", "list-error", "oversize", "changed"):
            with self.subTest(mode=mode):
                page = self.page(mode)
                self.assertFalse(page["complete"])
                self.assertTrue(page["enumeration_error"])
                self.assertEqual(page["dlcs"], [])
                self.assertEqual(page["next"], -1)

    def test_missing_truncated_or_unreadable_content_is_never_complete(self):
        for mode, suffix in (("missing", "1002"), ("truncated", "1003"),
                             ("content-error", "1004"), ("empty-content", "1005")):
            with self.subTest(mode=mode):
                page = self.page(mode)
                record = next(record for record in page["dlcs"] if record["title_id"].endswith(suffix))
                self.assertFalse(record["complete"])
                self.assertNotIn("cnmt_content_id", record)
                self.assertNotIn("payload_content_ids", record)
                self.assertTrue(page["complete"])

    def test_invalid_storage_or_cursor_is_rejected(self):
        for storage, cursor in (("system", 0), ("sd", 1), ("sd", 8208)):
            self.assertIn("error", self.page(storage=storage, cursor=cursor))


if __name__ == "__main__":
    unittest.main()
