import numpy as np
import pytest
from pipeline.mesh_sample import interpolate
from pipeline.terrain import encode_grid,decode_mesh

def test_barycentric_mesh_height_linear():
    bounds=(100,20,101,21)
    h=np.array([[100,200],[150,250]],dtype=float)
    m=decode_mesh(encode_grid(bounds,h))
    assert interpolate(m,bounds,100.25,20.25)==pytest.approx(137.5,abs=.01)
    assert interpolate(m,bounds,100.75,20.75)==pytest.approx(212.5,abs=.01)
