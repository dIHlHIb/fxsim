function mdl = build()
%BUILD  Dye recipe card: combinational shade -> rounded doses + widths.
%   Shade (0-based address) selects a row of the recipe card. Amber and Blue
%   are the nominal words rounded down to multiples of 2^(10-b), where b is
%   the column width (AmberBits = 8, BlueBits = 7). Output words equal the
%   rounded nominal words (units 1/256 mL), so the real output value is word*2^-8.

    bA = 8;  bB = 7;                          % chosen column widths (6..10)
    nomA = [48 135 269 379 641 804];          % nominal words, Amber
    nomB = [96 256 421 509 703 928];          % nominal words, Blue
    stepA = 2^(10 - bA);
    stepB = 2^(10 - bB);
    tblA = floor(nomA / stepA) * stepA;       % rounded words
    tblB = floor(nomB / stepB) * stepB;

    mdl = 'dye_card';
    if bdIsLoaded(mdl), close_system(mdl, 0); end
    new_system(mdl);
    set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
        'FixedStep', '0.25', 'StartTime', '0', 'StopTime', '10', ...
        'SaveOutput', 'off', 'SaveFormat', 'Dataset');

    % Root inport
    add_block('simulink/Sources/In1', [mdl '/Shade'], 'Position', [30 60 60 74]);
    set_param([mdl '/Shade'], 'OutDataTypeStr', 'fixdt(0,3,0)', ...
        'SampleTime', '0.25', 'PortDimensions', '1');

    % Amber / Blue lookups: direct address (zero-based index)
    add_block('simulink/Lookup Tables/Direct Lookup Table (n-D)', [mdl '/AmberLUT'], ...
        'Position', [150 20 230 60]);
    set_param([mdl '/AmberLUT'], 'NumberOfTableDimensions', '1', ...
        'Table', mat2str(tblA / 256), 'TableDataTypeStr', 'fixdt(0,10,8)', ...
        'SampleTime', '0.25', 'DiagnosticForOutOfRangeInput', 'None');
    add_block('simulink/Lookup Tables/Direct Lookup Table (n-D)', [mdl '/BlueLUT'], ...
        'Position', [150 90 230 130]);
    set_param([mdl '/BlueLUT'], 'NumberOfTableDimensions', '1', ...
        'Table', mat2str(tblB / 256), 'TableDataTypeStr', 'fixdt(0,10,8)', ...
        'SampleTime', '0.25');

    % Width constants
    add_block('simulink/Sources/Constant', [mdl '/AmberBitsConst'], ...
        'Position', [150 170 200 190]);
    set_param([mdl '/AmberBitsConst'], 'Value', num2str(bA), ...
        'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.25');
    add_block('simulink/Sources/Constant', [mdl '/BlueBitsConst'], ...
        'Position', [150 220 200 240]);
    set_param([mdl '/BlueBitsConst'], 'Value', num2str(bB), ...
        'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.25');

    % Root outports
    outs = {'Amber', 'fixdt(0,10,8)', 'AmberLUT', 1; ...
            'Blue', 'fixdt(0,10,8)', 'BlueLUT', 1; ...
            'AmberBits', 'fixdt(0,5,0)', 'AmberBitsConst', 1; ...
            'BlueBits', 'fixdt(0,5,0)', 'BlueBitsConst', 1};
    for k = 1:size(outs, 1)
        y = 60 + (k - 1) * 60;
        add_block('simulink/Sinks/Out1', [mdl '/' outs{k,1}], ...
            'Position', [330 y 360 y + 14]);
        set_param([mdl '/' outs{k,1}], 'OutDataTypeStr', outs{k,2}, ...
            'SampleTime', '0.25', 'PortDimensions', '1');
    end

    % Wiring
    add_line(mdl, 'Shade/1', 'AmberLUT/1', 'autorouting', 'on');
    add_line(mdl, 'Shade/1', 'BlueLUT/1', 'autorouting', 'on');
    add_line(mdl, 'AmberLUT/1', 'Amber/1', 'autorouting', 'on');
    add_line(mdl, 'BlueLUT/1', 'Blue/1', 'autorouting', 'on');
    add_line(mdl, 'AmberBitsConst/1', 'AmberBits/1', 'autorouting', 'on');
    add_line(mdl, 'BlueBitsConst/1', 'BlueBits/1', 'autorouting', 'on');
end
