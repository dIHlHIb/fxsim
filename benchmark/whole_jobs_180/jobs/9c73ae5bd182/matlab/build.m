function mdl = build()
%BUILD Construct the foil-stamp pitch tracker model and return its name.
%   Quarter-mm integer accounting is done with fixed-point fixdt types
%   (scale 2^-2), so every quantity is exact.
%   Pitch = 37.25 mm (149 quarters). Residue starts at 1.25 mm (5 quarters).
mdl = 'foil_stamp_pitch';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125');

T = '0.125';
% root inport / outports
add_block('simulink/Sources/In1', [mdl '/travel'], 'Position', [30 60 60 74], ...
    'OutDataTypeStr', 'fixdt(0,7,2)', 'PortDimensions', '1', 'SampleTime', T);
add_block('simulink/Sinks/Out1', [mdl '/strike'], 'Position', [820 60 850 74], ...
    'OutDataTypeStr', 'fixdt(0,2,0)', 'PortDimensions', '1', 'SampleTime', T);
add_block('simulink/Sinks/Out1', [mdl '/residue'], 'Position', [820 200 850 214], ...
    'OutDataTypeStr', 'fixdt(0,9,2)', 'PortDimensions', '1', 'SampleTime', T);

% state: residue accrued before this tick (1.25 mm at start)
add_block('simulink/Discrete/Unit Delay', [mdl '/residue_prev'], 'Position', [30 200 70 230], ...
    'InitialCondition', '1.25', 'SampleTime', T);

% accumulated distance including this tick
add_block('simulink/Math Operations/Sum', [mdl '/accum'], 'Position', [150 100 180 140], ...
    'Inputs', '++', 'OutDataTypeStr', 'fixdt(0,9,2)', 'RndMeth', 'Floor', ...
    'SaturateOnIntegerOverflow', 'off');

% pitch constant
add_block('simulink/Sources/Constant', [mdl '/pitch'], 'Position', [150 300 200 320], ...
    'Value', '37.25', 'OutDataTypeStr', 'fixdt(0,9,2)', 'SampleTime', T);

% strike decision: accum >= pitch
add_block('simulink/Logic and Bit Operations/Relational Operator', [mdl '/ge_pitch'], ...
    'Position', [260 60 300 100], 'Operator', '>=');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/strike_cvt'], ...
    'Position', [360 60 400 100], 'OutDataTypeStr', 'fixdt(0,2,0)', ...
    'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

% candidate residues: accum - pitch (signed), accum (signed)
add_block('simulink/Math Operations/Sum', [mdl '/accum_less_pitch'], 'Position', [260 240 290 280], ...
    'Inputs', '+-', 'OutDataTypeStr', 'fixdt(1,10,2)', 'RndMeth', 'Floor', ...
    'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/accum_s'], ...
    'Position', [260 130 290 160], 'OutDataTypeStr', 'fixdt(1,10,2)', ...
    'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

add_block('simulink/Signal Routing/Switch', [mdl '/select'], 'Position', [420 150 460 210], ...
    'Criteria', 'u2 >= Threshold', 'Threshold', '1');

add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/residue_cvt'], ...
    'Position', [520 170 560 200], 'OutDataTypeStr', 'fixdt(0,9,2)', ...
    'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

% wiring
add_line(mdl, 'travel/1', 'accum/1');
add_line(mdl, 'residue_prev/1', 'accum/2');
add_line(mdl, 'accum/1', 'ge_pitch/1');
add_line(mdl, 'pitch/1', 'ge_pitch/2');
add_line(mdl, 'ge_pitch/1', 'strike_cvt/1');
add_line(mdl, 'strike_cvt/1', 'strike/1');
add_line(mdl, 'accum/1', 'accum_s/1');
add_line(mdl, 'accum/1', 'accum_less_pitch/1');
add_line(mdl, 'pitch/1', 'accum_less_pitch/2');
add_line(mdl, 'accum_less_pitch/1', 'select/1');
add_line(mdl, 'strike_cvt/1', 'select/2');
add_line(mdl, 'accum_s/1', 'select/3');
add_line(mdl, 'select/1', 'residue_cvt/1');
add_line(mdl, 'residue_cvt/1', 'residue/1');
add_line(mdl, 'residue_cvt/1', 'residue_prev/1');
end
