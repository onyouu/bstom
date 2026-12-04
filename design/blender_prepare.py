"""Blender script: import the delivered editable GLB meshes, save a scene.
Run inside Blender's Scripting workspace; no external Python packages required.
Not executed here because Blender is not installed on this host.
"""
import bpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
collection = bpy.data.collections.new('Bstom proposal v1')
bpy.context.scene.collection.children.link(collection)
positions = {'naru':(-1.65,-1.1,0),'sol':(0,-1.95,0),'mio':(1.65,-1.1,0),'user':(0,2.05,0)}
for name,position in positions.items():
    bpy.ops.import_scene.gltf(filepath=str(ROOT/'static'/'assets'/f'{name}.glb'))
    imported=list(bpy.context.selected_objects)
    parent=bpy.data.objects.new(name,None)
    collection.objects.link(parent)
    for obj in imported:
        if obj.parent is None:
            obj.parent=parent
        for existing in list(obj.users_collection):existing.objects.unlink(obj)
        collection.objects.link(obj)
        if obj.type=='MESH':
            for poly in obj.data.polygons:poly.use_smooth=True
    parent.location=position
    # glTF +Z front converts to Blender -Y on import. User faces toward table.
    import math
    parent.rotation_euler.z=math.atan2(-position[0],position[1])
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'design'/'bstom-proposal.blend'))
print('Saved editable capsule meshes in bstom-proposal.blend')
