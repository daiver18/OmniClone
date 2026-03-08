.class public Lcom/omniclone/hook/SignatureBypass;
.super Ljava/lang/Object;
.source "SignatureBypass.java"

# static fields
.field private static initialized:Z

.field private static originalSigHex:Ljava/lang/String;


# direct methods
.method static constructor <clinit>()V
    .locals 1

    const/4 v0, 0x0
    sput-boolean v0, Lcom/omniclone/hook/SignatureBypass;->initialized:Z

    return-void
.end method

.method public constructor <init>()V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

.method public static init(Landroid/content/Context;)V
    .locals 8
    .param p0, "context"

    # Check if already initialized
    sget-boolean v0, Lcom/omniclone/hook/SignatureBypass;->initialized:Z
    if-eqz v0, :cond_not_init
    return-void

    :cond_not_init
    const/4 v0, 0x1
    sput-boolean v0, Lcom/omniclone/hook/SignatureBypass;->initialized:Z

    :try_start
    # Step 1: Read signature hex from assets/omniclone_sig.hex
    invoke-virtual {p0}, Landroid/content/Context;->getAssets()Landroid/content/res/AssetManager;
    move-result-object v0

    const-string v1, "omniclone_sig.hex"
    invoke-virtual {v0, v1}, Landroid/content/res/AssetManager;->open(Ljava/lang/String;)Ljava/io/InputStream;
    move-result-object v0

    # Read all bytes from stream
    invoke-virtual {v0}, Ljava/io/InputStream;->available()I
    move-result v1
    new-array v2, v1, [B
    invoke-virtual {v0, v2}, Ljava/io/InputStream;->read([B)I
    invoke-virtual {v0}, Ljava/io/InputStream;->close()V

    # Convert bytes to String (the hex)
    new-instance v3, Ljava/lang/String;
    const-string v4, "UTF-8"
    invoke-direct {v3, v2, v4}, Ljava/lang/String;-><init>([BLjava/lang/String;)V
    invoke-virtual {v3}, Ljava/lang/String;->trim()Ljava/lang/String;
    move-result-object v3
    sput-object v3, Lcom/omniclone/hook/SignatureBypass;->originalSigHex:Ljava/lang/String;

    # Step 2: Convert hex to byte array
    invoke-static {v3}, Lcom/omniclone/hook/SignatureBypass;->hexToBytes(Ljava/lang/String;)[B
    move-result-object v4

    # Step 3: Create spoofed Signature object
    new-instance v5, Landroid/content/pm/Signature;
    invoke-direct {v5, v4}, Landroid/content/pm/Signature;-><init>([B)V

    # Step 4: Get PackageManager and hook it
    invoke-virtual {p0}, Landroid/content/Context;->getPackageManager()Landroid/content/pm/PackageManager;
    move-result-object v6

    invoke-virtual {p0}, Landroid/content/Context;->getPackageName()Ljava/lang/String;
    move-result-object v7

    # Get mPM field from ApplicationPackageManager
    invoke-virtual {v6}, Ljava/lang/Object;->getClass()Ljava/lang/Class;
    move-result-object v0
    const-string v1, "mPM"
    invoke-virtual {v0, v1}, Ljava/lang/Class;->getDeclaredField(Ljava/lang/String;)Ljava/lang/reflect/Field;
    move-result-object v0

    const/4 v1, 0x1
    invoke-virtual {v0, v1}, Ljava/lang/reflect/Field;->setAccessible(Z)V

    # Get original IPackageManager instance
    invoke-virtual {v0, v6}, Ljava/lang/reflect/Field;->get(Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v1

    # Load IPackageManager class
    const-string v2, "android.content.pm.IPackageManager"
    invoke-static {v2}, Ljava/lang/Class;->forName(Ljava/lang/String;)Ljava/lang/Class;
    move-result-object v2

    # Create proxy
    invoke-virtual {p0}, Landroid/content/Context;->getClassLoader()Ljava/lang/ClassLoader;
    move-result-object v3

    const/4 v4, 0x1
    new-array v4, v4, [Ljava/lang/Class;
    const/4 v5, 0x0

    # Re-create spoofed sig (v5 was reused)
    sget-object v6, Lcom/omniclone/hook/SignatureBypass;->originalSigHex:Ljava/lang/String;
    invoke-static {v6}, Lcom/omniclone/hook/SignatureBypass;->hexToBytes(Ljava/lang/String;)[B
    move-result-object v6
    new-instance v5, Landroid/content/pm/Signature;
    invoke-direct {v5, v6}, Landroid/content/pm/Signature;-><init>([B)V

    # Get IPackageManager class for proxy array
    const-string v6, "android.content.pm.IPackageManager"
    invoke-static {v6}, Ljava/lang/Class;->forName(Ljava/lang/String;)Ljava/lang/Class;
    move-result-object v6
    const/4 v4, 0x1
    new-array v4, v4, [Ljava/lang/Class;
    const/4 v0, 0x0
    aput-object v6, v4, v0

    # Create InvocationHandler
    new-instance v6, Lcom/omniclone/hook/PMHandler;
    invoke-virtual {p0}, Landroid/content/Context;->getPackageName()Ljava/lang/String;
    move-result-object v7
    invoke-direct {v6, v1, v7, v5}, Lcom/omniclone/hook/PMHandler;-><init>(Ljava/lang/Object;Ljava/lang/String;Landroid/content/pm/Signature;)V

    # Create proxy instance
    invoke-static {v3, v4, v6}, Ljava/lang/reflect/Proxy;->newProxyInstance(Ljava/lang/ClassLoader;[Ljava/lang/Class;Ljava/lang/reflect/InvocationHandler;)Ljava/lang/Object;
    move-result-object v3

    # Set proxy back to mPM field
    invoke-virtual {p0}, Landroid/content/Context;->getPackageManager()Landroid/content/pm/PackageManager;
    move-result-object v4
    invoke-virtual {v4}, Ljava/lang/Object;->getClass()Ljava/lang/Class;
    move-result-object v5
    const-string v6, "mPM"
    invoke-virtual {v5, v6}, Ljava/lang/Class;->getDeclaredField(Ljava/lang/String;)Ljava/lang/reflect/Field;
    move-result-object v5
    const/4 v6, 0x1
    invoke-virtual {v5, v6}, Ljava/lang/reflect/Field;->setAccessible(Z)V
    invoke-virtual {v5, v4, v3}, Ljava/lang/reflect/Field;->set(Ljava/lang/Object;Ljava/lang/Object;)V

    :try_end
    .catch Ljava/lang/Exception; {:try_start .. :try_end} :catch_all

    return-void

    :catch_all
    move-exception v0
    invoke-virtual {v0}, Ljava/lang/Exception;->printStackTrace()V
    return-void
.end method


.method private static hexToBytes(Ljava/lang/String;)[B
    .locals 6
    .param p0, "hex"

    invoke-virtual {p0}, Ljava/lang/String;->length()I
    move-result v0

    div-int/lit8 v1, v0, 0x2
    new-array v2, v1, [B

    const/4 v3, 0x0

    :loop_start
    if-ge v3, v0, :loop_end

    # Get two hex chars and convert to byte
    add-int/lit8 v4, v3, 0x2
    invoke-virtual {p0, v3, v4}, Ljava/lang/String;->substring(II)Ljava/lang/String;
    move-result-object v4

    const/16 v5, 0x10
    invoke-static {v4, v5}, Ljava/lang/Integer;->parseInt(Ljava/lang/String;I)I
    move-result v4

    int-to-byte v4, v4

    div-int/lit8 v5, v3, 0x2
    aput-byte v4, v2, v5

    add-int/lit8 v3, v3, 0x2
    goto :loop_start

    :loop_end
    return-object v2
.end method
