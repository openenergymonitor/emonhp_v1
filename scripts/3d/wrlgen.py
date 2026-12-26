"""VRML generator for KiCad custom 3D models.
Authoring frame: footprint-local mm, X/Y in board plane, Z up from board top surface.
File transform (verified empirically): file = (X/2.54, -Y/2.54, Z/2.54).
"""
import math

class Wrl:
    def __init__(self):
        self.materials = {}   # name -> dict
        self.meshes = []      # (material_name, verts_file, faces)

    def material(self, name, diffuse, specular=(0.1,0.1,0.1), shininess=0.3, ambient=0.5, transparency=0.0):
        self.materials[name] = dict(diffuse=diffuse, specular=specular, shininess=shininess,
                                    ambient=ambient, transparency=transparency)

    def add_mesh(self, mat, verts_fp, faces):
        """verts_fp: list of (X,Y,Z) mm in footprint frame. faces: list of index tuples (CCW outward)."""
        verts_file = [(x/2.54, -y/2.54, z/2.54) for (x,y,z) in verts_fp]
        # Y-mirror in the encode flips orientation: author CW in fp frame so
        # triangles are CCW-outward in file space (KiCad computes normals there)
        faces = [tuple(reversed(f)) for f in faces]
        self.meshes.append((mat, verts_file, faces))

    def box(self, mat, x0, x1, y0, y1, z0, z1):
        v = [(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),
             (x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)]
        # faces CCW viewed from outside (fp frame, right-handed with Z up, Y "down" in board file but numerically standard)
        f = [(0,3,2,1),      # bottom (z0), viewed from below: CCW
             (4,5,6,7),      # top
             (0,1,5,4),      # -Y side
             (2,3,7,6),      # +Y side
             (1,2,6,5),      # +X side
             (3,0,4,7)]      # -X side
        # triangulate quads
        tris = []
        for q in f:
            tris.append((q[0],q[1],q[2]))
            tris.append((q[0],q[2],q[3]))
        self.add_mesh(mat, v, tris)

    def cylinder(self, mat, p0, p1, r, n=24, caps=True):
        """Cylinder from point p0 to p1 (fp mm), radius r."""
        p0 = tuple(float(c) for c in p0); p1 = tuple(float(c) for c in p1)
        axis = [p1[i]-p0[i] for i in range(3)]
        L = math.sqrt(sum(c*c for c in axis))
        axis = [c/L for c in axis]
        # find orthogonal basis
        up = (0,0,1) if abs(axis[2]) < 0.9 else (1,0,0)
        u = [axis[1]*up[2]-axis[2]*up[1], axis[2]*up[0]-axis[0]*up[2], axis[0]*up[1]-axis[1]*up[0]]
        lu = math.sqrt(sum(c*c for c in u)); u = [c/lu for c in u]
        w = [axis[1]*u[2]-axis[2]*u[1], axis[2]*u[0]-axis[0]*u[2], axis[0]*u[1]-axis[1]*u[0]]
        verts = []
        for p in (p0, p1):
            for i in range(n):
                a = 2*math.pi*i/n
                verts.append((p[0] + r*(math.cos(a)*u[0] + math.sin(a)*w[0]),
                              p[1] + r*(math.cos(a)*u[1] + math.sin(a)*w[1]),
                              p[2] + r*(math.cos(a)*u[2] + math.sin(a)*w[2])))
        faces = []
        for i in range(n):
            j = (i+1) % n
            # side quad: p0 ring i, p0 ring j, p1 ring j, p1 ring i  (CCW outward)
            faces.append((i, j, n+j))
            faces.append((i, n+j, n+i))
        if caps:
            c0 = len(verts); verts.append(p0)
            c1 = len(verts); verts.append(p1)
            for i in range(n):
                j = (i+1) % n
                faces.append((c0, j, i))        # bottom cap (viewed from -axis): CCW
                faces.append((c1, n+i, n+j))    # top cap
        self.add_mesh(mat, verts, faces)

    def write(self, path):
        out = ['#VRML V2.0 utf8', '# custom model generated for emonhp_v1 renders', '']
        for name, m in self.materials.items():
            d = m['diffuse']; s = m['specular']
            out.append(f'Shape {{ appearance Appearance {{ material DEF {name} Material {{')
            out.append(f'	ambientIntensity {m["ambient"]}')
            out.append(f'	diffuseColor {d[0]} {d[1]} {d[2]}')
            out.append(f'	specularColor {s[0]} {s[1]} {s[2]}')
            out.append('	emissiveColor 0.0 0.0 0.0')
            out.append(f'	transparency {m["transparency"]}')
            out.append(f'	shininess {m["shininess"]}')
            out.append('	} } }')
        for mat, verts, faces in self.meshes:
            pts = ','.join(f'{v[0]:.5f} {v[1]:.5f} {v[2]:.5f}' for v in verts)
            idx = ','.join(','.join(str(i) for i in f) + ',-1' for f in faces)
            out.append('Shape { geometry IndexedFaceSet {')
            out.append(f'	creaseAngle 0.5')
            out.append(f'	coordIndex [{idx}]')
            out.append(f'	coord Coordinate {{ point [{pts}] }}')
            out.append('	}')
            out.append(f'appearance Appearance {{ material USE {mat} }}')
            out.append('}')
        open(path, 'w').write('\n'.join(out) + '\n')
