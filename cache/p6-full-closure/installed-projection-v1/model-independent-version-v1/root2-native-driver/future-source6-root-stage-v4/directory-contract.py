import stat

def directory_security_identity(identity):
    assert type(identity) is list and len(identity)==10 and all(type(value) is int for value in identity)
    assert stat.S_ISDIR(identity[2])
    return tuple(identity[index] for index in (0,1,2,3,4,9))

def ancestry_security_contract(before,after):
    if type(before) is not list or type(after) is not list or len(before)!=len(after):return False,[]
    deltas=[]
    for old,new in zip(before,after,strict=True):
        if type(old) is not dict or type(new) is not dict or set(old)!={'path','identity'} or set(new)!={'path','identity'}:return False,[]
        if old['path']!=new['path']:return False,[]
        left,right=old['identity'],new['identity']
        if not(type(left) is list and type(right) is list and len(left)==len(right)==10):return False,[]
        if not all(type(value) is int for value in left+right):return False,[]
        if stat.S_ISDIR(left[2]) and stat.S_ISDIR(right[2]):
            if directory_security_identity(left)!=directory_security_identity(right):return False,[]
            changed=[name for index,name in ((5,'st_nlink'),(6,'st_size'),(7,'st_mtime_ns'),(8,'st_ctime_ns'))if left[index]!=right[index]]
            if changed:deltas.append({'path':old['path'],'allowed_directory_metadata_fields':changed})
        elif stat.S_ISREG(left[2]) and stat.S_ISREG(right[2]):
            if left!=right:return False,[]
        else:return False,[]
    return True,deltas
