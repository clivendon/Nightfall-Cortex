package app.larpcode.echo;

import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;

/** One read-only grant for the installer. No caller-controlled filesystem path. */
public final class UpdateProvider extends ContentProvider {
    static final Uri URI=Uri.parse("content://app.larpcode.echo.update/Nightfall-Relay.apk");
    static final String TYPE="application/vnd.android.package-archive";
    static File verified(Context context) {
        return new File(context.getCacheDir(),"Nightfall-Relay.apk");
    }

    @Override public boolean onCreate(){return true;}
    @Override public String getType(Uri uri){return URI.equals(uri)?TYPE:null;}
    @Override public ParcelFileDescriptor openFile(Uri uri,String mode) throws FileNotFoundException {
        if(!URI.equals(uri) || !"r".equals(mode))throw new FileNotFoundException();
        return ParcelFileDescriptor.open(verified(getContext()),ParcelFileDescriptor.MODE_READ_ONLY);
    }
    @Override public Cursor query(Uri uri,String[] columns,String where,String[] args,String sort) {
        if(!URI.equals(uri))return null;
        File apk=verified(getContext());
        if(columns==null)columns=new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE};
        MatrixCursor cursor=new MatrixCursor(columns,1);
        MatrixCursor.RowBuilder row=cursor.newRow();
        for(String name:columns) {
            if(OpenableColumns.DISPLAY_NAME.equals(name))row.add(apk.getName());
            else if(OpenableColumns.SIZE.equals(name))row.add(apk.length());
            else row.add(null);
        }
        return cursor;
    }
    @Override public Uri insert(Uri uri,ContentValues values){throw new UnsupportedOperationException();}
    @Override public int update(Uri uri,ContentValues values,String where,String[] args){throw new UnsupportedOperationException();}
    @Override public int delete(Uri uri,String where,String[] args){throw new UnsupportedOperationException();}
}
