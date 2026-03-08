.class public Lcom/omniclone/hook/PMHandler;
.super Ljava/lang/Object;
.source "PMHandler.java"

# interfaces
.implements Ljava/lang/reflect/InvocationHandler;

# instance fields
.field private original:Ljava/lang/Object;
.field private targetPackage:Ljava/lang/String;
.field private spoofedSignature:Landroid/content/pm/Signature;


# direct methods
.method public constructor <init>(Ljava/lang/Object;Ljava/lang/String;Landroid/content/pm/Signature;)V
    .locals 0
    .param p1, "original"
    .param p2, "targetPackage"
    .param p3, "spoofedSignature"

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    iput-object p1, p0, Lcom/omniclone/hook/PMHandler;->original:Ljava/lang/Object;
    iput-object p2, p0, Lcom/omniclone/hook/PMHandler;->targetPackage:Ljava/lang/String;
    iput-object p3, p0, Lcom/omniclone/hook/PMHandler;->spoofedSignature:Landroid/content/pm/Signature;

    return-void
.end method


# virtual methods
.method public invoke(Ljava/lang/Object;Ljava/lang/reflect/Method;[Ljava/lang/Object;)Ljava/lang/Object;
    .locals 5
    .param p1, "proxy"
    .param p2, "method"
    .param p3, "args"
    .annotation system Ldalvik/annotation/Throws;
        value = {
            Ljava/lang/Throwable;
        }
    .end annotation

    # Invoke the original method
    iget-object v0, p0, Lcom/omniclone/hook/PMHandler;->original:Ljava/lang/Object;
    invoke-virtual {p2, v0, p3}, Ljava/lang/reflect/Method;->invoke(Ljava/lang/Object;[Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v0

    # Check if this is getPackageInfo
    invoke-virtual {p2}, Ljava/lang/reflect/Method;->getName()Ljava/lang/String;
    move-result-object v1
    const-string v2, "getPackageInfo"
    invoke-virtual {v1, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v1

    if-eqz v1, :return_result

    # Check if result is PackageInfo
    instance-of v1, v0, Landroid/content/pm/PackageInfo;
    if-eqz v1, :return_result

    # Cast to PackageInfo
    check-cast v0, Landroid/content/pm/PackageInfo;

    # Check if it's our target package
    iget-object v1, v0, Landroid/content/pm/PackageInfo;->packageName:Ljava/lang/String;
    if-eqz v1, :return_result_recast

    iget-object v2, p0, Lcom/omniclone/hook/PMHandler;->targetPackage:Ljava/lang/String;
    invoke-virtual {v2, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v3

    if-nez v3, :spoof_sig

    # Also check if package contains "clone" (for flexible matching)
    const-string v3, "clone"
    invoke-virtual {v1, v3}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v3

    if-eqz v3, :return_result_recast

    :spoof_sig
    # Spoof the signatures array
    iget-object v1, v0, Landroid/content/pm/PackageInfo;->signatures:[Landroid/content/pm/Signature;
    if-eqz v1, :try_signing_info

    array-length v2, v1
    if-lez v2, :try_signing_info

    # Replace signatures array with our spoofed one
    const/4 v1, 0x1
    new-array v1, v1, [Landroid/content/pm/Signature;
    const/4 v2, 0x0
    iget-object v3, p0, Lcom/omniclone/hook/PMHandler;->spoofedSignature:Landroid/content/pm/Signature;
    aput-object v3, v1, v2
    iput-object v1, v0, Landroid/content/pm/PackageInfo;->signatures:[Landroid/content/pm/Signature;

    :try_signing_info
    # Try to spoof signingInfo for API 28+ (may fail on older APIs)
    :try_start_signing
    iget-object v1, v0, Landroid/content/pm/PackageInfo;->signingInfo:Landroid/content/pm/SigningInfo;
    if-eqz v1, :return_result_recast

    # Get mSigningDetails via reflection
    invoke-virtual {v1}, Ljava/lang/Object;->getClass()Ljava/lang/Class;
    move-result-object v2
    const-string v3, "mSigningDetails"
    invoke-virtual {v2, v3}, Ljava/lang/Class;->getDeclaredField(Ljava/lang/String;)Ljava/lang/reflect/Field;
    move-result-object v2

    const/4 v3, 0x1
    invoke-virtual {v2, v3}, Ljava/lang/reflect/Field;->setAccessible(Z)V

    invoke-virtual {v2, v1}, Ljava/lang/reflect/Field;->get(Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v3

    if-eqz v3, :return_result_recast

    # Get signatures field from SigningDetails
    invoke-virtual {v3}, Ljava/lang/Object;->getClass()Ljava/lang/Class;
    move-result-object v4
    const-string v1, "signatures"
    invoke-virtual {v4, v1}, Ljava/lang/Class;->getDeclaredField(Ljava/lang/String;)Ljava/lang/reflect/Field;
    move-result-object v4

    const/4 v1, 0x1
    invoke-virtual {v4, v1}, Ljava/lang/reflect/Field;->setAccessible(Z)V

    # Set spoofed signature
    const/4 v1, 0x1
    new-array v1, v1, [Landroid/content/pm/Signature;
    const/4 v2, 0x0
    iget-object v0, p0, Lcom/omniclone/hook/PMHandler;->spoofedSignature:Landroid/content/pm/Signature;
    aput-object v0, v1, v2
    invoke-virtual {v4, v3, v1}, Ljava/lang/reflect/Field;->set(Ljava/lang/Object;Ljava/lang/Object;)V

    :try_end_signing
    .catch Ljava/lang/Exception; {:try_start_signing .. :try_end_signing} :catch_signing

    goto :return_result

    :catch_signing
    move-exception v0
    # Silently ignore — API level may not have signingInfo

    :return_result_recast
    # v0 is already the result (PackageInfo casted back to Object)

    :return_result
    return-object v0
.end method
