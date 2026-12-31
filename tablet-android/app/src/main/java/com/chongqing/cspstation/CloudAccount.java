package com.chongqing.cspstation;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import java.io.*;
import java.nio.file.Files;
import java.security.KeyStore;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import java.util.Arrays;
import org.json.JSONObject;

/** Import once from the package-private directory, bind to this installation. */
final class CloudAccount {
    private static final String ALIAS="helios.iotda.v1";

    static JSONObject load(Context context) throws Exception {
        File dir=context.getNoBackupFilesDir();
        File input=new File(dir,"iotda.import"), saved=new File(dir,"iotda.bin");
        KeyStore store=KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        if(!store.containsAlias(ALIAS)){
            KeyGenerator gen=KeyGenerator.getInstance("AES","AndroidKeyStore");
            gen.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes("GCM").setEncryptionPaddings("NoPadding").setKeySize(256).build());
            gen.generateKey();
        }
        SecretKey key=(SecretKey)store.getKey(ALIAS,null);
        Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
        if(input.isFile()){
            try{
                byte[] raw=Files.readAllBytes(input.toPath());
                try{
                    new IoTCloud(new JSONObject(new String(raw,"UTF-8")));
                    cipher.init(Cipher.ENCRYPT_MODE,key);
                    File tmp=new File(dir,"iotda.tmp");
                    try(FileOutputStream out=new FileOutputStream(tmp)){
                        out.write(cipher.getIV());
                        out.write(cipher.doFinal(raw));
                        out.getFD().sync();
                    }
                    if(!tmp.renameTo(saved))throw new IOException();
                }finally{Arrays.fill(raw,(byte)0);}
            }finally{Files.deleteIfExists(input.toPath());}
        }
        byte[] blob=Files.readAllBytes(saved.toPath());
        cipher.init(Cipher.DECRYPT_MODE,key,new GCMParameterSpec(128,blob,0,12));
        byte[] raw=cipher.doFinal(blob,12,blob.length-12);
        try{return new JSONObject(new String(raw,"UTF-8"));}
        finally{Arrays.fill(raw,(byte)0);}
    }
}
