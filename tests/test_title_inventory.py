"""Exercise application inventory classification and pagination with synthetic metadata."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1] / "firmware"
DRIVER = r'''
#include <stdbool.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "utf8-text.h"
typedef uint64_t u64;typedef uint32_t u32;typedef int32_t s32;typedef unsigned Result;
typedef unsigned NcmStorageId;typedef unsigned NcmContentMetaDatabase;
typedef struct{u64 id;u32 version;unsigned type;}NcmContentMetaKey;
typedef struct{u64 application_id;}NsApplicationRecord;
typedef struct{char name[512];}NacpLanguageEntry;
typedef struct{NacpLanguageEntry entry;}NacpStruct;
typedef struct{NacpStruct nacp;}NsApplicationControlData;
enum{NcmStorageId_SdCard,NcmStorageId_BuiltInUser,NcmStorageId_GameCard,
     NcmContentMetaType_Application,NcmContentMetaType_Patch,NsApplicationControlSource_Storage};
#define R_FAILED(rc) ((rc)!=0)
#define R_SUCCEEDED(rc) ((rc)==0)
#define SD_COOPERATE() ((void)0)
enum { NcmContentMetaType_Unknown=10,NcmContentMetaType_AddOnContent,NcmContentInstallType_Full };
typedef int FsDeviceOperator;
static const char *mode;
static const u64 extra=0x0100000000800000ULL;
static Result fsOpenDeviceOperator(FsDeviceOperator*d){*d=1;return !strcmp(mode,"presence-error");}
static Result fsDeviceOperatorIsSdCardInserted(FsDeviceOperator*d,bool*out){(void)d;*out=true;return 0;}
static Result fsDeviceOperatorIsGameCardInserted(FsDeviceOperator*d,bool*out){(void)d;*out=!strcmp(mode,"card-error");return 0;}
static void fsDeviceOperatorClose(FsDeviceOperator*d){*d=0;}
static Result ncmContentMetaDatabaseList(NcmContentMetaDatabase*d,s32*total,s32*written,NcmContentMetaKey*out,s32 cap,
                                         unsigned type,u64 id,u64 first,u64 last,unsigned install) {
 if(type!=NcmContentMetaType_Unknown||id||first||last!=UINT64_MAX||install!=NcmContentInstallType_Full)return 1;
 *total=*written=0;
 if(*d==NcmStorageId_BuiltInUser){
  if(!strcmp(mode,"db-error"))return 1;
  if(!strcmp(mode,"base-present")){*total=*written=1;out[0]=(NcmContentMetaKey){extra,0,NcmContentMetaType_Application};}
  return 0;
 }
 *total=2;*written=cap<2?cap:2;
 if(cap==2&&!strcmp(mode,"changed"))*total=3;
 if(!strcmp(mode,"too-many"))*total=8193;
 for(int i=0;i<*written;i++){
  out[i]=(NcmContentMetaKey){extra+0x1012+i*2,0,NcmContentMetaType_AddOnContent};
  if(!strcmp(mode,"unrelated"))out[i].id+=0x2000;
  if(!strcmp(mode,"patch")||(!strcmp(mode,"both")&&i))out[i]=(NcmContentMetaKey){extra+0x800,0,NcmContentMetaType_Patch};
 }
 return 0;
}
static Result nsInitialize(void){return 0;}static void nsExit(void){}
static Result ncmInitialize(void){return 0;}static void ncmExit(void){}
static Result ncmOpenContentMetaDatabase(NcmContentMetaDatabase*d,NcmStorageId s){*d=s;return s==NcmStorageId_GameCard;}
static void ncmContentMetaDatabaseClose(NcmContentMetaDatabase*d){(void)d;}
static Result nsListApplicationRecord(NsApplicationRecord*r,s32 size,s32 cursor,s32*count){
 (void)size;(void)cursor;r[0].application_id=0x0100000000400000ULL;
 r[1].application_id=extra;*count=2;
 if(!strcmp(mode,"sparse")){
  for(unsigned i=2;i<17;i++)r[i].application_id=0x0100000000000000ULL+i*0x2000;
  *count=17;
 }
 return 0;
}
static Result ncmContentMetaDatabaseGetLatestContentMetaKey(NcmContentMetaDatabase*d,NcmContentMetaKey*k,u64 id){
 (void)d;if(id==extra)return 1;k->type=(id&0x800)?NcmContentMetaType_Patch:NcmContentMetaType_Application;
 k->version=(id&0x800)?2031616:0;return 0;
}
static Result nsGetApplicationControlData(unsigned source,u64 id,NsApplicationControlData*c,size_t size,u64*actual){
 (void)source;(void)id;memset(c,0,size);strcpy(c->nacp.entry.name,"Sample game");
 *actual=size;
 if(!strcmp(mode,"failure"))return 1;
 return 0;
}
static Result nacpGetLanguageEntry(NacpStruct*c,NacpLanguageEntry**entry){*entry=&c->entry;return 0;}
static bool sd_reply(int fd,const char*s){(void)fd;fputs(s,stdout);return true;}
static bool sd_error(int fd,const char*s){(void)fd;(void)s;return false;}
static bool sd_string(int fd,const char*s){(void)fd;putchar('"');for(;*s;s++){if(*s=='"'||*s=='\\')putchar('\\');putchar(*s);}putchar('"');return true;}
'''


class TitleInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        header = (HERE / "usb-resident/source/system-info.h").read_text()
        titles = header[header.index("/* NS records"):]
        source = root / "titles.c"
        source.write_text(DRIVER + titles + '\nint main(int argc,char**argv){(void)argc;mode=argv[1];return native_titles(1,0)?0:1;}\n')
        cls.exe = root / "titles"
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                        "-I" + str(HERE / "usb-resident/source"), str(source), "-o", str(cls.exe)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def title(self, mode):
        return json.loads(subprocess.check_output([str(self.exe), mode]))["titles"][0]

    def page(self, mode):
        return json.loads(subprocess.check_output([str(self.exe), mode]))

    def test_only_confirmed_non_base_entries_are_excluded(self):
        for mode, reason in (("normal", "dlc_only"), ("patch", "patch_only"), ("both", "patch_and_dlc_only")):
            with self.subTest(mode=mode):
                page = self.page(mode)
                self.assertTrue(page["complete"])
                self.assertEqual(len(page["titles"]), 1)
                self.assertEqual(page["excluded"], [{"title_id": "0100000000800000", "reason": reason}])

    def test_missing_evidence_and_unreadable_metadata_are_incomplete(self):
        for mode in ("presence-error", "db-error", "card-error", "unrelated", "base-present", "changed", "too-many"):
            with self.subTest(mode=mode):
                page = self.page(mode)
                self.assertFalse(page["complete"])
                self.assertEqual(page["excluded"][0]["reason"], "unresolved")
                self.assertEqual(len(page["titles"]), 1)

    def test_cursor_counts_ns_records_including_exclusions(self):
        page = self.page("sparse")
        self.assertTrue(page["complete"])
        self.assertEqual(len(page["titles"]), 15)
        self.assertEqual(page["next"], 16)

    def test_patch_metadata(self):
        self.assertEqual(self.title("normal")["patch_version"], 2031616)
        self.assertEqual(self.title("failure")["name"], "")


if __name__ == "__main__":
    unittest.main()
